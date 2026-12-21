"""Deterministic commerce policies shared by REST and future MCP adapters."""
import hashlib
import json
import math
import os
import re
import secrets
from decimal import Decimal, ROUND_HALF_UP
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import CartItem, CartPolicy, Confirmation, Dish, Order, Recovery, Restaurant, User, now

def fail(code: str, message: str, status: int = 409):
    raise HTTPException(status, detail={"code": code, "message": message})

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

def compatible(user, dish):
    if user.diet == "jain":
        diet_ok = dish.diet in {"veg", "jain"} and dish.jain_friendly
    elif user.diet == "veg":
        diet_ok = dish.diet in {"veg", "jain"}
    elif user.diet == "eggetarian":
        diet_ok = dish.diet in {"veg", "jain", "eggetarian"}
    else:
        diet_ok = dish.diet in {"veg", "jain", "eggetarian", "nonveg"}
    if not diet_ok:
        return "DIET_VIOLATION"
    if user.allergens and (dish.allergens is None or allergen_keys(user.allergens) & allergen_keys(dish.allergens)):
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

def restaurant_view(user, r):
    km, source = distance(user, r)
    # Free-form restaurant descriptions are intentionally omitted from agent-facing results.
    return {"id": r.id, "name": r.name, "city": r.city, "cuisine": r.cuisine, "rating": r.rating, "is_open": r.is_open,
            "distance_km": round(km, 2), "distance_source": source}

def dish_view(user, r, d):
    return {"id": d.id, "restaurant_id": r.id, "name": d.name, "cuisine": d.cuisine, "diet": d.diet,
            "jain_friendly": d.jain_friendly, "spice_level": d.spice_level, "allergens": d.allergens,
            "price": rupees(d.price_paise), "prep_minutes": d.prep_minutes, "delivery_eta_minutes": eta(user, r, d),
            "rating": d.rating, "available": d.available}

def get_restaurant(db, user, rid):
    r = db.get(Restaurant, rid)
    if not r or r.city.casefold() != user.city.casefold():
        fail("NOT_FOUND", "Restaurant not found in your city", 404)
    return r

def dish_matches(user, r, d, *, cuisine=None, max_price=None, max_eta=None, min_rating=None, spice=None, diet=None, allergens=None, query=None):
    if not d.available or compatible(user, d):
        return False
    if cuisine and normalize(cuisine) not in {normalize(x) for x in r.cuisine + [d.cuisine]}:
        return False
    if max_price is not None and d.price_paise > paise(max_price):
        return False
    if max_eta is not None and eta(user, r, d) > max_eta:
        return False
    if min_rating is not None and d.rating < min_rating:
        return False
    if spice and normalize(d.spice_level) != normalize(spice):
        return False
    if diet:
        allowed = {"veg": {"veg", "jain"}, "jain": {"veg", "jain"}, "eggetarian": {"veg", "jain", "eggetarian"}, "nonveg": {"veg", "jain", "eggetarian", "nonveg"}}
        if d.diet not in allowed[diet] or (diet == "jain" and not d.jain_friendly):
            return False
    if allergens and (d.allergens is None or allergen_keys(allergens) & allergen_keys(d.allergens)):
        return False
    if query and normalize(query) not in normalize(d.name + " " + r.name + " " + d.cuisine):
        return False
    return True

def search_restaurants(db, user, *, min_rating=None, include_closed=False, limit=50, offset=0, **filters):
    rows = db.execute(select(Restaurant, Dish).join(Dish, Dish.restaurant_id == Restaurant.id)).all()
    grouped = {}
    for r, d in rows:
        if r.city.casefold() != user.city.casefold() or (not include_closed and not r.is_open):
            continue
        if min_rating is not None and r.rating < min_rating:
            continue
        if dish_matches(user, r, d, **filters):
            grouped.setdefault(r.id, (r, []))[1].append(dish_view(user, r, d))
    output = []
    for r, dishes in grouped.values():
        dishes.sort(key=lambda d: (d["price"], d["delivery_eta_minutes"], d["id"]))
        output.append({**restaurant_view(user,r), "matching_dishes": dishes, "min_price": min(d["price"] for d in dishes),
                       "min_delivery_eta_minutes": min(d["delivery_eta_minutes"] for d in dishes)})
    output.sort(key=lambda r: (-r["rating"], r["min_delivery_eta_minutes"], r["id"]))
    return {"restaurants": output[offset:offset+limit], "total": len(output)}

def policy(db,user):
    return db.get(CartPolicy,user.id)

def check_rules(db,user,r,d):
    p=policy(db,user)
    rules=p.rules if p else {}
    if rules and not dish_matches(user,r,d,diet=rules.get("diet"),allergens=rules.get("allergens"),max_eta=rules.get("max_eta")):
        fail("REQUEST_CONSTRAINT", "Dish conflicts with current order requirements")

def discount_for(subtotal, coupon):
    if coupon == "GENIE10" and subtotal >= 30000:
        return min(subtotal//10,10000)
    if coupon == "FEAST50" and subtotal >= 60000:
        return 5000
    return 0

def cart_snapshot(db, user, validate=False):
    rows = db.execute(select(CartItem, Dish, Restaurant).join(Dish, CartItem.dish_id == Dish.id)
                      .join(Restaurant, Dish.restaurant_id == Restaurant.id).where(CartItem.user_id == user.id)
                      .order_by(CartItem.dish_id)).all()
    items = []
    total = 0
    for item, d, r in rows:
        if validate:
            check_dish(user, r, d)
            check_rules(db,user,r,d)
        total += d.price_paise * item.quantity
        items.append({**dish_view(user, r, d), "restaurant_name": r.name, "quantity": item.quantity,
                      "line_total": rupees(d.price_paise * item.quantity)})
    p=policy(db,user)
    rules=p.rules if p else {}
    coupon=p.coupon if p else None
    subtotal=total
    discount=discount_for(subtotal,coupon)
    total-=discount
    budget=min(user.budget_paise,paise(rules["max_total"])) if rules.get("max_total") else user.budget_paise
    if validate and total > budget:
        fail("BUDGET_EXCEEDED", "Cart exceeds your current budget")
    return {"items": items, "subtotal":rupees(subtotal),"discount":rupees(discount),"coupon":coupon,"rules":rules,"total": rupees(total), "budget": rupees(budget), "version": user.cart_version,
            "delivery_eta_minutes": max((i["delivery_eta_minutes"] for i in items), default=0), "requires_extra_approval": total > 200000}

def check_dish(user, r, d):
    if r.city.casefold() != user.city.casefold():
        fail("CITY_MISMATCH", "Restaurant is outside your delivery city")
    if not r.is_open:
        fail("RESTAURANT_CLOSED", "Restaurant is closed")
    if not d.available:
        fail("DISH_UNAVAILABLE", "Dish is unavailable")
    violation = compatible(user, d)
    if violation:
        fail(violation, "Dish conflicts with your dietary or allergen profile")

def change_cart(db, user, dish_id, quantity, *, increment=False):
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
    db.flush()
    snapshot = cart_snapshot(db, user, validate=quantity > 0)
    db.commit()
    return snapshot

def fingerprint(snapshot, user):
    payload = {"items": snapshot["items"], "total": snapshot["total"], "address": user.address, "city": user.city,
               "diet": user.diet, "allergens": user.allergens, "budget": user.budget_paise, "rules":snapshot.get("rules"),"coupon":snapshot.get("coupon")}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

def preview(db, user):
    snapshot = cart_snapshot(db, user, validate=True)
    if not snapshot["items"]:
        fail("EMPTY_CART", "Cart is empty")
    c = Confirmation(id=secrets.token_urlsafe(32), user_id=user.id, cart_version=user.cart_version,
                     snapshot_hash=fingerprint(snapshot,user), expires_at=now()+int(os.getenv("CONFIRMATION_TTL_SECONDS","300")))
    db.add(c)
    db.commit()
    return {**snapshot, "confirmation_id": c.id, "expires_at": c.expires_at}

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
    return {**snapshot, "confirmation_id": replacement.id, "expires_at": replacement.expires_at, "extra_approval_recorded": True}

def place_order(db, user, confirmation_id):
    c, snapshot = valid_confirmation(db, user, confirmation_id)
    if snapshot["requires_extra_approval"] and not c.high_value_approved:
        fail("EXTRA_APPROVAL_REQUIRED", "Orders above ₹2,000 require separate approval")
    order = Order(user_id=user.id, confirmation_id=c.id, items=snapshot["items"], total_paise=paise(snapshot["total"]),
                  city=user.city, address=user.address)
    c.consumed = True
    for item in db.scalars(select(CartItem).where(CartItem.user_id == user.id)):
        db.delete(item)
    user.cart_version += 1
    p=policy(db,user)
    if p:
        p.rules={}
        p.coupon=None
    db.add(order)
    db.flush()
    for rec in db.scalars(select(Recovery).where(Recovery.user_id==user.id,Recovery.status=="CART_PREPARED",Recovery.prepared_cart_version==c.cart_version)):
        if any(i["id"]==rec.replacement_dish_id for i in snapshot["items"]):
            rec.status="REPLACED";rec.replacement_order_id=order.id
    db.commit()
    return order_view(order)

STATUSES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]

def order_view(order):
    interval = max(1, int(os.getenv("ORDER_STAGE_SECONDS", "15")))
    elapsed = max(0, now() - order.created_at)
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
