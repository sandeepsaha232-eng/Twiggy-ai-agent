"""Deterministic commerce policies shared by REST and future MCP adapters."""
import hashlib
import json
import math
import os
import re
import secrets
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo
from decimal import Decimal, ROUND_HALF_UP
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from .models import (
    CartItem, CartPolicy, CheckoutReceipt, Confirmation, CouponStock, Dish, DishStock, Feast, FeastCart,
    Order, Promotion, Recovery, Restaurant, RestaurantCharges, User, now,
)

def fail(code: str, message: str, status: int = 409):
    raise HTTPException(status, detail={"code": code, "message": message})

def order_writes_disabled():
    return any(os.getenv(flag, "").lower() == "true" for flag in ("DISABLE_ORDER_PLACEMENT", "STRIPE_TEST_PAYMENTS"))

def require_order_writes():
    if order_writes_disabled():
        fail("ORDER_PLACEMENT_DISABLED", "Order placement is disabled in this evaluation instance.", 403)

def paise(value):
    return int((Decimal(str(value)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

def rupees(value):
    return value / 100

ALIASES = {
    "peanut": {"peanut", "peanuts", "groundnut", "groundnuts", "moongfali", "arachis", "peanut oil", "groundnut oil"},
    "milk": {"milk", "dairy", "lactose", "whey", "casein", "butter", "paneer", "cheese", "cream", "ghee"},
    "egg": {"egg", "eggs", "albumin"},
    "wheat": {"wheat", "gluten", "maida", "atta", "flour"},
    "soy": {"soy", "soya", "soybean", "soybeans", "tofu"},
    "tree nuts": {"tree nut", "tree nuts", "almond", "almonds", "cashew", "cashews", "walnut", "walnuts", "pistachio", "pistachios", "hazelnut", "hazelnuts", "nuts"},
    "shellfish": {"shellfish", "shrimp", "prawn", "prawns", "crab", "lobster"},
    "fish": {"fish", "seafood"},
    "sesame": {"sesame", "til", "tahini"},
}

def normalize(text):
    return re.sub(r"[^a-z0-9]+", " ", str(text).casefold()).strip()

def allergen_keys(values):
    result = set()
    for value in values or []:
        norm = normalize(value)
        if norm:
            result.add(norm)
        for key, names in ALIASES.items():
            if any(re.search(r"\b" + re.escape(name) + r"\b", norm) for name in names):
                result.add(key)
        if norm in {"nuts", "nut"}:
            result.update({"peanut", "tree nuts"})
    return result

def diet_compatible(requested, classified, jain_friendly):
    allowed = {
        "veg": {"veg", "jain", "vegan"}, "jain": {"veg", "jain", "vegan"},
        "eggetarian": {"veg", "jain", "vegan", "eggetarian"},
        "nonveg": {"veg", "jain", "vegan", "eggetarian", "nonveg"},
        "vegan": {"vegan"},
    }
    return classified in allowed[requested] and (requested != "jain" or jain_friendly)

MEAT_INGREDIENTS = {"chicken", "beef", "mutton", "pork", "duck", "fish", "lamb", "gelatin", "lard"}
ROOT_VEGETABLES = {"onion", "garlic", "potato", "carrot", "radish", "beetroot", "turnip", "ginger",
                   "yam", "sweet potato", "cassava", "taro"}
INDIAN_CUISINES = {"indian", "north indian", "south indian", "bengali", "hyderabadi", "gujarati",
                   "maharashtrian", "rajasthani", "goan", "odisha", "assamese", "kashmiri"}

def ingredient_list(dish):
    return dish.ingredients.ingredients if dish.ingredients else None

def contains_ingredient(ingredients, words):
    return any(re.search(rf"\b{re.escape(name)}(?:s|es)?\b", ingredient)
               for ingredient in map(normalize, ingredients or []) for name in words)

def allergen_conflict(dish, avoid):
    if not avoid:
        return False
    trace = dish.ingredients.trace_allergens if dish.ingredients else None
    return dish.allergens is None or bool(allergen_keys(avoid) & allergen_keys(
        dish.allergens + (trace or []) + (ingredient_list(dish) or [])))

def dish_diet_ok(dish, diet):
    ingredients = ingredient_list(dish)
    if not diet_compatible(diet, dish.diet, dish.jain_friendly):
        return False
    if diet != "nonveg" and (contains_ingredient(ingredients, MEAT_INGREDIENTS) or
                             allergen_keys(ingredients) & {"fish", "shellfish"}):
        return False
    if diet == "vegan" and (allergen_keys((dish.allergens or []) + (ingredients or [])) & {"milk", "egg"}
                            or contains_ingredient(ingredients, {"honey"})):
        return False
    return diet != "jain" or not contains_ingredient(ingredients, ROOT_VEGETABLES)

def compatible(user, dish):
    if not dish_diet_ok(dish, user.diet):
        return "DIET_VIOLATION"
    if allergen_conflict(dish, user.allergens):
        return "ALLERGEN_VIOLATION"
    return None

def distance(user, restaurant):
    if None not in (user.latitude, user.longitude, restaurant.latitude, restaurant.longitude):
        lat1, lon1, lat2, lon2 = map(math.radians, (user.latitude, user.longitude, restaurant.latitude, restaurant.longitude))
        h = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
        return 6371 * 2 * math.asin(min(1, math.sqrt(h))), "coordinates"
    if restaurant.distance_km is not None:
        return restaurant.distance_km, "catalogue"
    return 3.0, "estimated_default"

def eta(user, restaurant, dish):
    km, _ = distance(user, restaurant)
    return dish.prep_minutes + math.ceil(km / 20 * 60)

# Every city in the organizer catalogue uses India Standard Time.
INDIA_TIME = ZoneInfo("Asia/Kolkata")
OPEN_HOURS_PATTERN = r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]-(?:[01][0-9]|2[0-3]):[0-5][0-9]$"


def restaurant_local_time():
    return datetime.now(INDIA_TIME).strftime("%H:%M")


def restaurant_is_open(restaurant, local_time=None):
    if not restaurant.is_open:
        return False
    hours = restaurant.schedule.open_hours if restaurant.schedule else None
    if not hours:
        return True
    start, end = hours.split("-")
    current = local_time if local_time is not None else restaurant_local_time()
    if start <= end:
        return start <= current < end
    return current >= start or current < end


def spice_matches(level, requested):
    level, requested = normalize(level), normalize(requested)
    if level == requested:
        return True
    bands = {"0": "low", "1": "low", "2": "medium", "3": "medium", "4": "high", "5": "high"}
    return bands.get(level) == requested


def restaurant_view(user, r, local_time=None):
    km, source = distance(user, r)
    # Free-form restaurant descriptions are intentionally omitted from agent-facing results.
    return {"id": r.id, "name": r.name, "city": r.city, "cuisine": r.cuisine, "rating": r.rating, "is_open": restaurant_is_open(r, local_time),
            "distance_km": round(km, 2), "distance_source": source}

def dish_view(user, r, d):
    return {"id": d.id, "restaurant_id": r.id, "name": d.name, "cuisine": d.cuisine, "diet": d.diet,
            "jain_friendly": d.jain_friendly, "spice_level": d.spice_level, "allergens": d.allergens,
            **({"trace_allergens": d.ingredients.trace_allergens} if d.ingredients else {}),
            "price": rupees(d.price_paise), "prep_minutes": d.prep_minutes, "delivery_eta_minutes": eta(user, r, d),
            "rating": d.rating, "available": d.available}

def get_restaurant(db, user, rid):
    r = db.get(Restaurant, rid)
    if not r or r.city.casefold() != user.city.casefold():
        fail("NOT_FOUND", "Restaurant not found in your city", 404)
    return r

def dish_matches(user, r, d, *, cuisine=None, max_price=None, max_eta=None, min_rating=None, spice=None, diet=None,
                 allergens=None, query=None, exclude_ingredients=None, required_diet=None, exclude_cuisines=None):
    if not d.available or compatible(user, d):
        return False
    if cuisine or exclude_cuisines:
        cuisines = {normalize(x) for x in r.cuisine + [d.cuisine]}
        if exclude_cuisines and cuisines & set(map(normalize, exclude_cuisines)):
            return False
        if cuisine and not cuisines.intersection(INDIAN_CUISINES if normalize(cuisine) == "indian" else {normalize(cuisine)}):
            return False
    if max_price is not None and d.price_paise > paise(max_price):
        return False
    if max_eta is not None and eta(user, r, d) > max_eta:
        return False
    if min_rating is not None and d.rating < min_rating:
        return False
    if spice and not spice_matches(d.spice_level, spice):
        return False
    if diet and not dish_diet_ok(d, diet):
        return False
    if required_diet and not dish_diet_ok(d, required_diet):
        return False
    if allergen_conflict(d, allergens):
        return False
    if exclude_ingredients:
        ingredients = ingredient_list(d)
        if ingredients is None or contains_ingredient(ingredients, set(map(normalize, exclude_ingredients))):
            return False
    if query and normalize(query) not in normalize(d.name + " " + r.name + " " + d.cuisine):
        return False
    return True

def search_restaurants(db, user, *, min_rating=None, min_dish_rating=None, include_closed=False, limit=50, offset=0, **filters):
    rows = db.execute(select(Restaurant, Dish).join(Dish, Dish.restaurant_id == Restaurant.id)).all()
    grouped = {}
    local_time = restaurant_local_time()
    for r, d in rows:
        if r.city.casefold() != user.city.casefold() or (not include_closed and not restaurant_is_open(r, local_time)):
            continue
        if min_rating is not None and r.rating < min_rating:
            continue
        if dish_matches(user, r, d, min_rating=min_dish_rating, **filters):
            grouped.setdefault(r.id, (r, []))[1].append(dish_view(user, r, d))
    output = []
    for r, dishes in grouped.values():
        dishes.sort(key=lambda d: (d["price"], d["delivery_eta_minutes"], d["id"]))
        output.append({**restaurant_view(user,r,local_time), "matching_dishes": dishes, "min_price": min(d["price"] for d in dishes),
                       "min_delivery_eta_minutes": min(d["delivery_eta_minutes"] for d in dishes)})
    output.sort(key=lambda r: (-r["rating"], r["min_delivery_eta_minutes"], r["id"]))
    return {"restaurants": output[offset:None if limit is None else offset+limit], "total": len(output)}

def rank_meals(db, user, request):
    active = policy(db, user)
    rules = active.rules if active else {}
    restaurants = search_restaurants(
        db, user, limit=None,
        max_price=min(rupees(user.budget_paise), rules.get("max_total") or rupees(user.budget_paise)),
        max_eta=min((v for v in (request.max_eta, rules.get("max_eta")) if v is not None), default=None),
        diet="veg" if request.objective == "unique_vegetarian" else None, required_diet=rules.get("diet"),
        allergens=rules.get("allergens"), exclude_ingredients=rules.get("exclude_ingredients"),
    )["restaurants"]
    if request.objective == "top_restaurant":
        if not restaurants:
            return []
        top_rating = restaurants[0]["rating"]
        eligible = [d for restaurant in restaurants if restaurant["rating"] == top_rating
                    for d in restaurant["matching_dishes"]]
        return [min(eligible, key=dish_cost_key)]
    if request.objective == "fastest_shortlist":
        shortlist = sorted(restaurants, key=lambda r: (r["min_price"], r["min_delivery_eta_minutes"], r["id"]))[:request.shortlist]
        return sorted((d for r in shortlist for d in r["matching_dishes"]),
                      key=lambda d: (d["delivery_eta_minutes"], d["price"], d["id"]))[:1]
    dishes = sorted((d for r in restaurants for d in r["matching_dishes"]), key=dish_cost_key)
    if request.objective == "unique_vegetarian":
        distinct = {}
        for dish in dishes:
            if dish["diet"] in {"veg", "jain", "vegan"}:
                distinct.setdefault(normalize(dish["name"]), dish)
        return list(distinct.values())[request.rank-1:request.rank]
    if request.objective == "best_within_margin":
        if not dishes:
            return []
        cap = paise(dishes[0]["price"]) + paise(request.price_margin)
        return sorted((d for d in dishes if paise(d["price"]) <= cap),
                      key=lambda d: (-d["rating"], *dish_cost_key(d)))[:1]
    benchmark = min((r["min_delivery_eta_minutes"] for r in restaurants
                     if r["rating"] < request.benchmark_rating), default=None)
    return [d for d in dishes if benchmark is None or d["delivery_eta_minutes"] < benchmark][:1]

def dish_cost_key(dish):
    return paise(dish["price"]), dish["delivery_eta_minutes"], dish["id"]

def policy(db,user):
    return db.get(CartPolicy,user.id)

def check_rules(db,user,r,d):
    p=policy(db,user)
    rules=p.rules if p else {}
    if rules and not dish_matches(user,r,d,diet=rules.get("diet"),allergens=rules.get("allergens"),max_eta=rules.get("max_eta"),
                                 exclude_ingredients=rules.get("exclude_ingredients")):
        fail("REQUEST_CONSTRAINT", "Dish conflicts with current order requirements")

BUILTIN_COUPONS = ("GENIE10", "FEAST50")

def discount_for(subtotal, coupon, configured=None):
    if configured is not None:
        return min(subtotal, configured.fixed_discount_paise) if subtotal >= configured.min_subtotal_paise else 0
    if coupon == "GENIE10" and subtotal >= 30000:
        return min(subtotal//10,10000)
    if coupon == "FEAST50" and subtotal >= 60000:
        return 5000
    return 0

def coupon_catalogue(db):
    custom = {row.code: row for row in db.scalars(select(Promotion))}
    exhausted = set(db.scalars(select(CouponStock.code).where(CouponStock.remaining == 0)))
    return {code: custom.get(code) for code in sorted(set(BUILTIN_COUPONS) | custom.keys()) if code not in exhausted}

def payable(db, lines, coupon=None, *, charges=None):
    """Price catalogue lines using integer paise and current synthetic charges."""
    subtotals = defaultdict(int)
    quantities = defaultdict(int)
    for restaurant_id, unit_paise, quantity in lines:
        subtotals[restaurant_id] += unit_paise * quantity
        quantities[restaurant_id] += quantity
    delivery = packaging = tax = 0
    if subtotals:
        if charges is None:
            charges = {row.restaurant_id: row for row in db.scalars(
                select(RestaurantCharges).where(RestaurantCharges.restaurant_id.in_(subtotals)))}
        for restaurant_id in subtotals.keys() & charges.keys():
            row = charges[restaurant_id]
            delivery += row.delivery_paise
            packing = row.packaging_paise_per_item * quantities[restaurant_id]
            packaging += packing
            # Tax each restaurant's food and packaging subtotal, then round half up.
            tax += ((subtotals[row.restaurant_id] + packing) * row.tax_basis_points + 5000) // 10000
    subtotal = sum(subtotals.values())
    discount = discount_for(subtotal, coupon, db.get(Promotion, coupon) if coupon else None)
    return {"subtotal": subtotal, "discount": discount, "delivery_fee": delivery, "packaging_fee": packaging,
            "tax": tax, "total": subtotal + delivery + packaging + tax - discount}

def quoted_dishes(db, user, *, max_total=None, exact_total=None, diet=None, spice=None, query=None,
                  best_coupon=False, distinct_restaurants=False):
    active = policy(db, user)
    rules = active.rules if active else {}
    cap = min(paise(value) for value in (rupees(user.budget_paise), rules.get("max_total"), max_total)
              if value is not None)
    restaurants = search_restaurants(db, user, limit=None, max_eta=rules.get("max_eta"),
                                     diet=diet, required_diet=rules.get("diet"), spice=spice, query=query,
                                     exclude_ingredients=rules.get("exclude_ingredients"),
                                     allergens=rules.get("allergens"))["restaurants"]
    charges = {row.restaurant_id: row for row in db.scalars(select(RestaurantCharges))}
    offers = coupon_catalogue(db) if best_coupon else {}
    results = []
    for restaurant in restaurants:
        matching = []
        for dish in restaurant["matching_dishes"]:
            unit = paise(dish["price"])
            discount, coupon = max(((discount_for(unit, code, terms), code) for code, terms in offers.items()), default=(0, None))
            price = payable(db, [(restaurant["id"], unit, 1)], charges=charges)
            price["discount"] = discount
            price["total"] -= discount
            if price["total"] <= cap and (exact_total is None or paise(exact_total) == price["total"]):
                matching.append({**dish, "restaurant": restaurant["name"], "coupon": coupon if discount else None,
                                 "charges_paise": price, "total_paise": price["total"]})
        matching.sort(key=quote_sort_key)
        results.extend(matching[:1] if distinct_restaurants else matching)
    return sorted(results, key=quote_sort_key)

def quote_sort_key(dish):
    return dish["total_paise"], dish["delivery_eta_minutes"], dish["id"]

def cart_snapshot(db, user, validate=False):
    rows = db.execute(select(CartItem, Dish, Restaurant).join(Dish, CartItem.dish_id == Dish.id)
                      .join(Restaurant, Dish.restaurant_id == Restaurant.id).where(CartItem.user_id == user.id)
                      .order_by(CartItem.dish_id)).all()
    items = []
    lines = []
    for item, d, r in rows:
        if validate:
            check_dish(user, r, d)
            check_rules(db,user,r,d)
        lines.append((r.id, d.price_paise, item.quantity))
        items.append({**dish_view(user, r, d), "restaurant_name": r.name, "quantity": item.quantity,
                      "line_total": rupees(d.price_paise * item.quantity)})
    p=policy(db,user)
    rules=p.rules if p else {}
    coupon=p.coupon if p else None
    price = payable(db, lines, coupon)
    total = price["total"]
    budget=min(user.budget_paise,paise(rules["max_total"])) if rules.get("max_total") else user.budget_paise
    if validate and total > budget:
        fail("BUDGET_EXCEEDED", f"Your budget is ₹{rupees(budget):g}. This cart totals ₹{rupees(total):g}, which is ₹{rupees(total-budget):g} over budget.")
    if validate:
        binding = db.get(FeastCart, user.id)
        if binding:
            assigned = defaultdict(int)
            for choice in binding.snapshot["selections"].values():
                assigned[choice["id"]] += choice["quantity"]
            if assigned != {item["id"]: item["quantity"] for item in items}:
                fail("GROUP_CHANGED", "The prepared cart changed. Review a fresh Feast plan.")
            validate_feast_assignment(db, binding.snapshot, total)
    return {"items": items, **{key: rupees(value) for key, value in price.items()},
            "coupon":coupon,"rules":rules,"budget": rupees(budget), "version": user.cart_version,
            "delivery_eta_minutes": max((i["delivery_eta_minutes"] for i in items), default=0), "requires_extra_approval": total > 200000}

def check_dish(user, r, d):
    if r.city.casefold() != user.city.casefold():
        fail("CITY_MISMATCH", "Restaurant is outside your delivery city")
    if not restaurant_is_open(r):
        fail("RESTAURANT_CLOSED", "Restaurant is closed")
    if not d.available:
        fail("DISH_UNAVAILABLE", "Dish is unavailable")
    violation = compatible(user, d)
    if violation:
        fail(violation, "Dish conflicts with your dietary or allergen profile")

def remove_incompatible_cart_items(db, user):
    rows = db.execute(select(CartItem, Dish, Restaurant).join(Dish, CartItem.dish_id == Dish.id)
                      .join(Restaurant, Dish.restaurant_id == Restaurant.id)
                      .where(CartItem.user_id == user.id))
    for item, dish, restaurant in rows:
        if restaurant.city.casefold() != user.city.casefold() or compatible(user, dish):
            db.delete(item)

def change_delivery_city(db, user, requested_city):
    city = next((name for name in db.scalars(select(Restaurant.city).distinct().order_by(Restaurant.city))
                 if name.casefold() == requested_city.casefold()), None)
    if city is None:
        fail("CITY_NOT_FOUND", "This city is missing from the current catalogue.", 404)
    if city.casefold() != user.city.casefold():
        user.city = city
        user.address = ""
        user.latitude = user.longitude = None
        user.cart_version += 1
        remove_incompatible_cart_items(db, user)
        db.commit()
    return {"city": city}

def write_cart_item(db, user, dish_id, quantity, *, increment=False):
    existing = db.get(CartItem, (user.id, dish_id))
    if quantity == 0:
        if existing:
            db.delete(existing)
            user.cart_version += 1
    else:
        d = db.get(Dish, dish_id)
        if not d:
            fail("NOT_FOUND", "Dish not found", 404)
        r = db.get(Restaurant, d.restaurant_id)
        check_dish(user, r, d)
        check_rules(db,user,r,d)
        count = quantity + (existing.quantity if increment and existing else 0)
        if count > 99:
            fail("QUANTITY_LIMIT", "Maximum quantity is 99")
        if existing:
            existing.quantity = count
        else:
            db.add(CartItem(user_id=user.id, dish_id=dish_id, quantity=count))
        user.cart_version += 1

def change_cart(db, user, dish_id, quantity, *, increment=False, expected_version=None):
    if expected_version is not None and expected_version != user.cart_version:
        fail("CART_VERSION_CONFLICT", "Your cart changed. Refresh it before changing the quantity.")
    write_cart_item(db, user, dish_id, quantity, increment=increment)
    db.flush()
    snapshot = cart_snapshot(db, user, validate=quantity > 0)
    db.commit()
    return snapshot

def add_cart_items(db, user, items):
    quantities = defaultdict(int)
    for item in items:
        quantities[item.dish_id] += item.quantity
    for dish_id, quantity in quantities.items():
        write_cart_item(db, user, dish_id, quantity, increment=True)
    db.flush()
    snapshot = cart_snapshot(db, user, validate=True)
    db.commit()
    return snapshot

def feast_profile(user):
    return {"diet": user.diet, "allergens": sorted(user.allergens), "city": user.city,
            "budget_paise": user.budget_paise}

def validate_feast_assignment(db, snapshot, total):
    feast = db.scalar(select(Feast).where(Feast.id == snapshot["id"]).with_for_update())
    if feast is None or feast.selections != snapshot["selections"] or set(feast.members) != set(snapshot["profiles"]):
        fail("GROUP_CHANGED", "Group members or selections changed. Review a fresh Feast plan.")
    members = db.scalars(select(User).where(User.id.in_(feast.members)).order_by(User.id).with_for_update()).all()
    if {member.id: feast_profile(member) for member in members} != snapshot["profiles"] or total > feast.budget_paise:
        fail("GROUP_CHANGED", "Group preferences or budget changed. Review a fresh Feast plan.")
    for member in members:
        choice = feast.selections[member.id]
        dish = db.get(Dish, choice["id"])
        if not dish:
            fail("GROUP_CHANGED", "A group selection is unavailable.")
        check_dish(member, db.get(Restaurant, dish.restaurant_id), dish)

def clear_feast_binding(db, user):
    if binding := db.get(FeastCart, user.id):
        db.delete(binding)

def fingerprint(snapshot, user):
    payload = {"items": snapshot["items"], "total": snapshot["total"], "address": user.address, "city": user.city,
               "diet": user.diet, "allergens": user.allergens, "budget": user.budget_paise, "rules":snapshot.get("rules"),"coupon":snapshot.get("coupon"),
               "charges": {key: snapshot[key] for key in ("delivery_fee", "packaging_fee", "tax") if snapshot.get(key)}}
    if not payload["charges"]:
        del payload["charges"]
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

def preview(db, user):
    snapshot = cart_snapshot(db, user, validate=True)
    if not snapshot["items"]:
        fail("EMPTY_CART", "Cart is empty")
    db.execute(update(Confirmation).where(Confirmation.user_id == user.id, ~Confirmation.consumed)
               .values(consumed=True))
    c = Confirmation(id=secrets.token_urlsafe(32), user_id=user.id, cart_version=user.cart_version,
                     snapshot_hash=fingerprint(snapshot,user), expires_at=now()+int(os.getenv("CONFIRMATION_TTL_SECONDS","300")))
    db.add(c)
    db.commit()
    return {**snapshot, "confirmation_id": c.id, "expires_at": c.expires_at, "delivery_address": user.address}

def valid_confirmation(db, user, confirmation_id):
    c = db.get(Confirmation, confirmation_id)
    if not c or c.user_id != user.id or c.consumed or c.expires_at <= now() or c.cart_version != user.cart_version:
        fail("INVALID_CONFIRMATION", "Preview the current cart again")
    snapshot = cart_snapshot(db, user, validate=True)
    if not snapshot["items"] or c.snapshot_hash != fingerprint(snapshot,user):
        fail("INVALID_CONFIRMATION", "Cart or profile changed; preview again")
    return c, snapshot

def approve_high_value(db, user, confirmation_id):
    c, snapshot = valid_confirmation(db, user, confirmation_id)
    if not snapshot["requires_extra_approval"]:
        fail("NOT_HIGH_VALUE", "Extra approval is not required")
    # Rotate the ID so a client must complete a distinct second approval step.
    c.consumed = True
    replacement = Confirmation(id=secrets.token_urlsafe(32), user_id=user.id, cart_version=user.cart_version,
                               snapshot_hash=c.snapshot_hash, expires_at=c.expires_at, high_value_approved=True)
    db.add(replacement)
    db.commit()
    return {**snapshot, "confirmation_id": replacement.id, "expires_at": replacement.expires_at,
            "delivery_address": user.address, "extra_approval_recorded": True}

def consume_checkout_stock(db, snapshot):
    """Consume configured limits inside the same transaction as the order."""
    for item in sorted(snapshot["items"], key=lambda line: line["id"]):
        stock = db.scalar(select(DishStock).where(DishStock.dish_id == item["id"]).with_for_update())
        if stock is not None:
            if stock.remaining < item["quantity"]:
                fail("INSUFFICIENT_STOCK", "The previewed quantity is no longer available.")
            stock.remaining -= item["quantity"]
    if snapshot.get("coupon") and snapshot["discount"] > 0:
        coupon = db.scalar(select(CouponStock).where(CouponStock.code == snapshot["coupon"]).with_for_update())
        if coupon is not None:
            if coupon.remaining == 0:
                fail("COUPON_EXHAUSTED", "That offer is no longer available. Review a new total before ordering.")
            coupon.remaining -= 1

def place_order(db, user, confirmation_id, *, idempotency_key=None):
    require_order_writes()
    if idempotency_key is not None:
        receipt = db.get(CheckoutReceipt, (user.id, idempotency_key))
        if receipt:
            order = db.get(Order, receipt.order_id)
            if order.confirmation_id != confirmation_id:
                fail("IDEMPOTENCY_CONFLICT", "This checkout key is bound to a different confirmation.")
            return order_view(order)
    confirmation, snapshot = approved_checkout(db, user, confirmation_id)
    order = create_approved_order(db, user, confirmation, snapshot)
    if idempotency_key is not None:
        db.add(CheckoutReceipt(user_id=user.id, key=idempotency_key, order_id=order.id))
    db.commit()
    return order_view(order)

def approved_checkout(db, user, confirmation_id):
    confirmation, snapshot = valid_confirmation(db, user, confirmation_id)
    if snapshot["requires_extra_approval"] and not confirmation.high_value_approved:
        fail("EXTRA_APPROVAL_REQUIRED", "Orders above ₹2,000 require separate approval")
    check_recovery_checkout(db, user, snapshot)
    return confirmation, snapshot

def check_recovery_checkout(db, user, snapshot):
    recoveries = prepared_recoveries(db, user, snapshot)
    for recovery in recoveries:
        original = owned_order(db, user, recovery.order_id)
        if original.cancelled_at is None:
            fail("ORIGINAL_ORDER_ACTIVE", "Resolve the original order before placing a replacement.")
    return recoveries

def create_approved_order(db, user, confirmation, snapshot):
    recoveries = check_recovery_checkout(db, user, snapshot)
    consume_checkout_stock(db, snapshot)
    order = Order(user_id=user.id, confirmation_id=confirmation.id, items=snapshot["items"], total_paise=paise(snapshot["total"]),
                  city=user.city, address=user.address)
    confirmation.consumed = True
    for item in db.scalars(select(CartItem).where(CartItem.user_id == user.id)):
        db.delete(item)
    clear_feast_binding(db, user)
    user.cart_version += 1
    p=policy(db,user)
    if p:
        p.rules={}
        p.coupon=None
    db.add(order)
    db.flush()
    for rec in recoveries:
        rec.status="REPLACED";rec.replacement_order_id=order.id
    return order

def prepared_recoveries(db, user, snapshot):
    dish_ids = [item["id"] for item in snapshot["items"]]
    return db.scalars(select(Recovery).where(Recovery.user_id == user.id, Recovery.status == "CART_PREPARED",
                                             Recovery.replacement_dish_id.in_(dish_ids))).all()

def discard_recovery_cart(db, user):
    db.execute(update(Recovery).where(Recovery.user_id == user.id, Recovery.status == "CART_PREPARED")
               .values(status="PROPOSED", replacement_dish_id=None, prepared_cart_version=None))

STATUSES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]

def order_view(order, *, at=None):
    interval = max(1, int(os.getenv("ORDER_STAGE_SECONDS", "15")))
    elapsed = max(0, (now() if at is None else at) - order.created_at)
    stage = min(elapsed // interval, len(STATUSES)-1)
    return {"id": order.id, "status": "CANCELLED" if order.cancelled_at else STATUSES[stage],
            "items": order.items, "total": rupees(order.total_paise), "city": order.city, "address": order.address,
            "created_at": order.created_at, "cancelled_at": order.cancelled_at,
            "history": [{"status":s,"at":order.created_at+i*interval} for i,s in enumerate(STATUSES[:min(stage+1, ((order.cancelled_at-order.created_at)//interval+1) if order.cancelled_at else stage+1)])] + ([{"status":"CANCELLED","at":order.cancelled_at}] if order.cancelled_at else [])}

def owned_order(db, user, oid):
    order = db.scalar(select(Order).where(Order.id == oid, Order.user_id == user.id))
    if not order:
        fail("NOT_FOUND", "Order not found", 404)
    return order

def cancel_order(db, user, oid):
    order = owned_order(db, user, oid)
    moment = now()
    current = order_view(order, at=moment)
    if current["status"] == "CANCELLED":
        return current
    if current["status"] not in {"PLACED", "ACCEPTED", "PREPARING"}:
        fail("CANCELLATION_NOT_ALLOWED", "Order has already left the restaurant")
    order.cancelled_at = moment
    db.commit()
    return order_view(order, at=moment)

def replace_cart_item(db,user,old_dish_id,new_dish_id):
    if old_dish_id==new_dish_id: return cart_snapshot(db,user)
    old=db.get(CartItem,(user.id,old_dish_id))
    if not old: fail("NOT_FOUND","Cart item does not exist",404)
    new=db.get(Dish,new_dish_id)
    if not new: fail("NOT_FOUND","Dish not found",404)
    r=db.get(Restaurant,new.restaurant_id)
    check_dish(user,r,new);check_rules(db,user,r,new)
    existing=db.get(CartItem,(user.id,new_dish_id))
    if existing:
        if existing.quantity+old.quantity>99: fail("QUANTITY_LIMIT","Maximum quantity is 99")
        existing.quantity+=old.quantity
    else: db.add(CartItem(user_id=user.id,dish_id=new_dish_id,quantity=old.quantity))
    db.delete(old);user.cart_version+=1;db.flush()
    snap=cart_snapshot(db,user,validate=True);db.commit();return snap
