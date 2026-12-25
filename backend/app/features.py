"""Additional features. All consequential actions go through commerce validation."""
import math
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from sqlalchemy import select
from fastapi import HTTPException
from . import commerce as c
from .models import CartPolicy, CartItem, Dish, DishStock, FeastCart, Restaurant, RestaurantCharges, Order, SavedAddress, ScheduledOrder, Feast, Recovery, User, now

def set_rules(db,user,rules):
    p=c.policy(db,user)
    if not p:
        p=CartPolicy(user_id=user.id,rules=rules)
        db.add(p)
    else:
        p.rules=rules
    user.cart_version+=1
    db.flush()
    snapshot=c.cart_snapshot(db,user,validate=True)
    db.commit()
    return snapshot

def coupon(db,user,code):
    if code and code.upper() not in c.coupon_catalogue(db):
        c.fail("INVALID_COUPON","Unknown or exhausted synthetic promotional code",400)
    p=c.policy(db,user)
    if not p:
        p=CartPolicy(user_id=user.id,rules={})
        db.add(p)
    p.coupon=code.upper() if code else None
    user.cart_version+=1
    db.flush()
    snapshot=c.cart_snapshot(db,user,validate=True)
    db.commit()
    return snapshot

def value_quote(db,user):
    snap=c.cart_snapshot(db,user)
    subtotal=c.paise(snap["subtotal"])
    full_total=c.paise(snap["total"])+c.paise(snap["discount"])
    minimums={"GENIE10":30000,"FEAST50":60000}
    offers=[]
    for code, terms in c.coupon_catalogue(db).items():
        minimum=terms.min_subtotal_paise if terms is not None else minimums.get(code,0)
        discount=c.discount_for(subtotal,code,terms)
        offers.append({"code":code,"discount":c.rupees(discount),"total":c.rupees(full_total-discount),
                       "eligible":discount>0,"minimum_subtotal":c.rupees(minimum),
                       "remaining_to_qualify":c.rupees(max(0,minimum-subtotal))})
    return {"subtotal":snap["subtotal"],"current_total":snap["total"],"delivery_fee":snap["delivery_fee"],
            "fee_note":"Quotes use configured synthetic charges and real platform fees are not available.",
            "offers":sorted(offers,key=lambda offer: (offer["total"],offer["code"])),
            "restaurant_comparison":[{"restaurant_id":dish["restaurant_id"],"restaurant":dish["restaurant"],
                "lowest_item_price":dish["price"],"delivery_fee":c.rupees(dish["charges_paise"]["delivery_fee"]),
                "estimated_total":c.rupees(dish["total_paise"]), "coupon":dish["coupon"]}
                for dish in c.quoted_dishes(db,user,best_coupon=True,distinct_restaurants=True)[:5]]}

def edit_checkout(db, user, edits):
    if user.cart_version != edits.cart_version:
        c.fail("CART_VERSION_CONFLICT", "Your cart changed. Review it before making these edits.")
    policy = c.policy(db,user)
    if policy is None:
        policy = CartPolicy(user_id=user.id,rules={})
        db.add(policy)
    if edits.diet:
        policy.rules = {**policy.rules,"diet":edits.diet}
    if edits.address_label:
        address = db.get(SavedAddress, (user.id, edits.address_label.casefold()))
        if address is None or address.city.casefold() != user.city.casefold():
            c.fail("ADDRESS_NOT_FOUND", "Choose a saved address in your delivery city.")
        user.address = address.address
        user.latitude = user.longitude = None
    for item in edits.removals:
        line = db.get(CartItem, (user.id, item.dish_id))
        if line is None or line.quantity < item.quantity:
            c.fail("CART_ITEM_CHANGED", "That quantity is no longer in the cart.")
        c.write_cart_item(db,user,item.dish_id,line.quantity-item.quantity)
        db.flush()
    for item in edits.additions:
        c.write_cart_item(db,user,item.dish_id,item.quantity,increment=True)
        db.flush()
    if edits.coupon_rank:
        draft = c.cart_snapshot(db,user)
        subtotal = c.paise(draft["subtotal"])
        available = [(c.discount_for(subtotal, code, terms), code)
                     for code,terms in c.coupon_catalogue(db).items()]
        ranked = [code for discount,code in sorted(available, key=lambda offer: (-offer[0], offer[1])) if discount]
        if edits.coupon_rank > len(ranked):
            c.fail("COUPON_NOT_AVAILABLE", "There are not enough valid coupons for this cart.")
        policy.coupon = ranked[edits.coupon_rank-1]
    user.cart_version += 1
    db.flush()
    snapshot = c.cart_snapshot(db,user,validate=True)
    db.commit()
    return snapshot

def portions(people, servings_per_item, appetite):
    multiplier={"light":0.75,"regular":1.0,"hearty":1.5}[appetite]
    return {"people":people,"servings_per_item":servings_per_item,"appetite":appetite,
            "suggested_quantity":max(1,math.ceil(people*multiplier/servings_per_item)),
            "note":"Approximate serving count, not nutritional advice; confirm the restaurant's portion size."}

def mixed_portions(adults, children, light_eaters, serving_sizes):
    people = adults + children
    if not 1 <= people <= 100 or not 0 <= light_eaters <= people:
        c.fail("INVALID_GROUP_SIZE", "Light eaters must count among the specified adults and children.", 400)
    base = adults * 8 + children * 4
    min_demand = base - 2 * min(adults, light_eaters) - max(0, light_eaters - adults)
    max_demand = base - min(children, light_eaters) - 2 * max(0, light_eaters - children)
    return {"people": people, "adults": adults, "children": children, "light_eaters": light_eaters,
            "min_servings": min_demand / 8, "max_servings": max_demand / 8,
            "options": [{"servings_per_dish": size, "min_dishes": math.ceil(min_demand / (8 * size)),
                         "max_dishes": math.ceil(max_demand / (8 * size))} for size in serving_sizes],
            "assumptions": "The estimate assumes one adult serving, half a serving per child, and 25% less per light eater. Light eaters are included in the adult and child counts. Confirm the actual portion sizes with the restaurant."}

def schedule(db,user,cid,due_at, *, delivery_local=None, timezone_name=None):
    c.require_order_writes()
    confirmation,snapshot=c.valid_confirmation(db,user,cid)
    schedule_details = {}
    if delivery_local is not None:
        try:
            zone = ZoneInfo(timezone_name)
        except (ZoneInfoNotFoundError, ValueError):
            c.fail("INVALID_TIMEZONE", "Choose a supported IANA timezone.", 400)
        instants = {local.astimezone(timezone.utc) for local in (
            delivery_local.replace(tzinfo=zone, fold=0), delivery_local.replace(tzinfo=zone, fold=1),
        ) if local.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) == delivery_local}
        if len(instants) != 1:
            c.fail("AMBIGUOUS_LOCAL_TIME", "Choose a local time that occurs once in that timezone.", 400)
        delivery_at = int(instants.pop().timestamp())
        due_at = delivery_at - snapshot["delivery_eta_minutes"] * 60
        schedule_details = {"delivery_at": delivery_at, "timezone": timezone_name}
    if not now()+60 <= due_at <= now()+30*86400:
        c.fail("INVALID_SCHEDULE","Choose a time between one minute and 30 days ahead",400)
    if snapshot["requires_extra_approval"] and not confirmation.high_value_approved:
        c.fail("EXTRA_APPROVAL_REQUIRED","Additional approval is required")
    if c.prepared_recoveries(db, user, snapshot):
        c.fail("RECOVERY_SCHEDULE_UNSUPPORTED", "Review replacement orders through regular checkout.")
    if binding := db.get(FeastCart, user.id):
        schedule_details["feast_assignment"] = binding.snapshot
        db.delete(binding)
    record=ScheduledOrder(user_id=user.id,confirmation_id=cid,due_at=due_at,
        snapshot={**snapshot,**schedule_details,"city":user.city,"address":user.address,"diet":user.diet,"allergens":user.allergens})
    confirmation.consumed=True
    for item in db.scalars(select(CartItem).where(CartItem.user_id==user.id)):
        db.delete(item)
    p=c.policy(db,user)
    if p:
        p.rules={};p.coupon=None
    user.cart_version+=1
    db.add(record)
    db.commit()
    return scheduled_view(record)

def scheduled_view(s):
    return {"id":s.id,"due_at":s.due_at,"status":s.status,"snapshot":s.snapshot,"order_id":s.order_id,"reason":s.reason,
            "delivery_at":s.snapshot.get("delivery_at"),"timezone":s.snapshot.get("timezone"),
            "alternatives":s.snapshot.get("alternatives",[])}

def scheduled_alternatives(db, user, snapshot):
    rules = snapshot.get("rules", {})
    budget = min(c.paise(snapshot["total"]), user.budget_paise)
    restaurants = c.search_restaurants(
        db, user, max_price=c.rupees(budget), min_rating=None, max_eta=rules.get("max_eta"),
        diet=rules.get("diet"), exclude_ingredients=rules.get("exclude_ingredients"),
        allergens=snapshot.get("allergens", []) + rules.get("allergens", []),
    )["restaurants"]
    alternatives = []
    for restaurant in restaurants:
        for dish in restaurant["matching_dishes"]:
            quote = c.payable(db, [(restaurant["id"], c.paise(dish["price"]), 1)])
            if quote["total"] <= budget:
                alternatives.append({**dish, "restaurant": restaurant["name"], "total": c.rupees(quote["total"])})
    return sorted(alternatives, key=lambda dish: (dish["total"], dish["delivery_eta_minutes"], dish["id"]))[:5]

def owned_schedule(db,user,sid):
    s=db.scalar(select(ScheduledOrder).where(ScheduledOrder.user_id==user.id,ScheduledOrder.id==sid))
    if not s:
        c.fail("NOT_FOUND","Schedule not found",404)
    return s

def dispatch_due(db):
    if c.order_writes_disabled():
        return 0
    if db.bind.dialect.name=="sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    records=db.scalars(select(ScheduledOrder).where(ScheduledOrder.status=="SCHEDULED",ScheduledOrder.due_at<=now()).with_for_update(skip_locked=True)).all()
    for s in records:
        user=db.scalar(select(User).where(User.id==s.user_id).with_for_update())
        snap=s.snapshot
        try:
            if not user or user.city!=snap["city"] or user.address!=snap["address"]:
                raise ValueError("Delivery address changed")
            lines=[]
            rules=snap.get("rules",{})
            for item in snap["items"]:
                d=db.get(Dish,item["id"])
                if not d:
                    raise ValueError("Dish removed")
                r=db.get(Restaurant,d.restaurant_id)
                c.check_dish(user,r,d)
                if not c.dish_matches(user,r,d,diet=rules.get("diet"),allergens=rules.get("allergens"),max_eta=rules.get("max_eta"),
                                      exclude_ingredients=rules.get("exclude_ingredients")):
                    raise ValueError("Order requirements no longer match")
                if c.rupees(d.price_paise)!=item["price"]:
                    raise ValueError("Price changed")
                lines.append((r.id, d.price_paise, item["quantity"]))
            total=c.payable(db, lines, snap.get("coupon"))["total"]
            if total!=c.paise(snap["total"]) or total>user.budget_paise:
                raise ValueError("Price or budget changed")
            if assignment := snap.get("feast_assignment"):
                c.validate_feast_assignment(db, assignment, total)
            # A held schedule must roll back all resource consumption if any limit fails.
            with db.begin_nested():
                c.consume_checkout_stock(db, snap)
                order=Order(user_id=user.id,confirmation_id=s.confirmation_id,items=snap["items"],total_paise=total,city=user.city,address=user.address)
                db.add(order);db.flush()
            s.order_id=order.id;s.status="PLACED"
        except (ValueError,HTTPException) as e:
            # Infrastructure errors roll back rather than being swallowed.
            s.status="NEEDS_REVIEW";s.reason=str(e.detail if isinstance(e,HTTPException) else e)
            if isinstance(e, HTTPException) and e.detail.get("code") == "RESTAURANT_CLOSED" and user:
                s.reason = "The original restaurant is closed. Review the alternatives before placing a new order."
                s.snapshot = {**snap, "alternatives": scheduled_alternatives(db, user, snap)}
    db.commit()
    return len(records)

def calendar_text(s):
    stamp=datetime.fromtimestamp(s.snapshot.get("delivery_at", s.due_at),timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return "\r\n".join(["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//Twiggy//Genie Calendar//EN","BEGIN:VEVENT",
        f"UID:{s.id}@twiggy.local",f"DTSTAMP:{stamp}",f"DTSTART:{stamp}","SUMMARY:Twiggy scheduled food order","END:VEVENT","END:VCALENDAR",""])

def member(user):
    return {"name":user.name,"diet":user.diet,"allergens":user.allergens}

def feast_view(f):
    return {"id":f.id,"title":f.title,"city":f.city,"budget":c.rupees(f.budget_paise),"owner_id":f.owner_id,
            "members":f.members,"selections":f.selections,"join_path":f"/?feast={f.id}"}

def create_feast(db,user,title,budget):
    f=Feast(owner_id=user.id,title=title,city=user.city,budget_paise=c.paise(budget),members={user.id:member(user)},selections={})
    db.add(f);db.commit()
    return feast_view(f)

def find_feast(db,user,fid,join=False):
    f=db.scalar(select(Feast).where(Feast.id==fid).with_for_update())
    if not f or f.city.casefold()!=user.city.casefold() or (not join and user.id not in f.members):
        c.fail("NOT_FOUND","Group not found",404)
    return f

def join_feast(db,user,fid):
    f=find_feast(db,user,fid,join=True)
    f.members={**f.members,user.id:member(user)}
    db.commit()
    return feast_view(f)

def select_feast(db,user,fid,dish_id,quantity):
    f=find_feast(db,user,fid)
    d=db.get(Dish,dish_id)
    if not d: c.fail("NOT_FOUND","Dish not found",404)
    r=db.get(Restaurant,d.restaurant_id)
    c.check_dish(user,r,d)
    choice={**c.dish_view(user,r,d),"quantity":quantity}
    selections={**f.selections,user.id:choice}
    if sum(c.paise(v["price"])*v["quantity"] for v in selections.values())>f.budget_paise:
        c.fail("GROUP_BUDGET","Group total exceeds budget")
    f.selections=selections
    db.commit()
    return feast_view(f)

def optimize_feast(db,user,fid):
    f=find_feast(db,user,fid)
    actual=[db.get(User,mid) for mid in f.members]
    options=[]
    eligible = {member.id: [] for member in actual if member}
    stock = {row.dish_id: row.remaining for row in db.scalars(select(DishStock))}
    charges = {row.restaurant_id: row for row in db.scalars(select(RestaurantCharges))}
    for r,d in db.execute(select(Restaurant,Dish).join(Dish,Dish.restaurant_id==Restaurant.id).order_by(Dish.id)):
        if r.city.casefold()!=f.city.casefold() or not c.restaurant_is_open(r) or not d.available:
            continue
        if stock.get(d.id, 1) < 1 or d.price_paise > f.budget_paise:
            continue
        safe = [m for m in actual if m and m.city.casefold() == f.city.casefold() and not c.compatible(m,d)]
        for m in safe:
            eligible[m.id].append((r, d))
        if len(safe) == len(actual) and stock.get(d.id, len(actual)) >= len(actual):
            total=c.payable(db, [(r.id, d.price_paise, len(actual))], charges=charges)["total"]
            if total<=f.budget_paise:
                options.append({**c.dish_view(user,r,d),"quantity":len(actual),"group_total":c.rupees(total)})
    options.sort(key=lambda d:(d["group_total"],-d["rating"]))
    allocation = allocate_feast(db, f, eligible, stock, charges)
    return {"group":feast_view(f),"shared_options":options[:10],"allocation":allocation,
            "note":"Each participant can select separately. These proposals leave the cart unchanged."}

def allocate_feast(db, feast, eligible, stock, charges):
    """Find one verified feasible allocation, or exhaust the pruned search."""
    if len(eligible) != len(feast.members) or any(not choices for choices in eligible.values()):
        return {"status": "NO_COMPATIBLE_MEAL", "members_without_options": [
            member for member in feast.members if not eligible.get(member)
        ]}
    if len(eligible) > 20:
        return {"status": "SEARCH_LIMIT"}

    people = sorted(eligible, key=lambda member: (len(eligible[member]), member))
    for choices in eligible.values():
        choices.sort(key=lambda pair: (pair[1].price_paise, -pair[1].rating, pair[1].id))
    lower_bound = [0] * (len(people) + 1)
    for index in range(len(people) - 1, -1, -1):
        lower_bound[index] = lower_bound[index + 1] + eligible[people[index]][0][1].price_paise
    picks = []
    tried = 0

    def search(index, subtotal):
        nonlocal tried
        tried += 1
        if tried > 25_000 or subtotal + lower_bound[index] > feast.budget_paise:
            return None
        if index == len(people):
            total = c.payable(db, [(r.id, d.price_paise, 1) for r,d in picks], charges=charges)["total"]
            if total <= feast.budget_paise:
                return {"status": "FEASIBLE", "total_paise": total, "items": [
                    {"member_id": member, "dish_id": dish.id, "name": dish.name, "price": c.rupees(dish.price_paise)}
                    for member, (_, dish) in zip(people,picks,strict=True)
                ]}
            return None
        for r, d in eligible[people[index]]:
            if tried > 25_000 or subtotal + d.price_paise + lower_bound[index + 1] > feast.budget_paise:
                break
            remaining = stock.get(d.id)
            if remaining == 0:
                continue
            if remaining is not None:
                stock[d.id] -= 1
            picks.append((r, d))
            found = search(index + 1, subtotal + d.price_paise)
            picks.pop()
            if remaining is not None:
                stock[d.id] += 1
            if found:
                return found
        return None

    return search(0, 0) or {"status": "SEARCH_LIMIT" if tried > 25_000 else "NO_ALLOCATION_WITHIN_BUDGET"}

def guardian_report(db,user,oid,reason):
    order=c.owned_order(db,user,oid)
    existing=db.scalar(select(Recovery).where(Recovery.user_id==user.id,Recovery.order_id==oid,Recovery.status.in_(["PROPOSED","CART_PREPARED"])))
    if existing:
        return recovery_view(db,user,existing)
    rec=Recovery(user_id=user.id,order_id=oid,reason=reason)
    db.add(rec);db.commit()
    return recovery_view(db,user,rec)

def recovery_view(db,user,rec):
    order=c.owned_order(db,user,rec.order_id)
    budget=min(c.rupees(user.budget_paise),c.rupees(order.total_paise))
    results=c.search_restaurants(db,user,max_price=budget,max_eta=30,limit=5)
    return {"id":rec.id,"order_id":order.id,"reason":rec.reason,"status":rec.status,"replacement_order_id":rec.replacement_order_id,
            "suggestions":[d for r in results["restaurants"] for d in r["matching_dishes"]][:10],
            "policy":"No automatic charges or cancellation; review a replacement cart before ordering."}

def get_recovery(db,user,rid):
    rec=db.scalar(select(Recovery).where(Recovery.id==rid,Recovery.user_id==user.id))
    if not rec: c.fail("NOT_FOUND","Recovery not found",404)
    return rec

def prepare_recovery(db,user,rid,dish_id):
    rec=get_recovery(db,user,rid)
    if rec.status!="PROPOSED": c.fail("INVALID_RECOVERY","Recovery already processed")
    if c.cart_snapshot(db,user)["items"]: c.fail("CART_NOT_EMPTY","Review or clear your current cart first")
    dish=db.get(Dish,dish_id)
    if not dish: c.fail("NOT_FOUND","Dish not found",404)
    restaurant=db.get(Restaurant,dish.restaurant_id)
    c.check_dish(user,restaurant,dish);c.check_rules(db,user,restaurant,dish)
    db.add(CartItem(user_id=user.id,dish_id=dish_id,quantity=1));user.cart_version+=1
    db.flush()
    snap=c.cart_snapshot(db,user,validate=True)
    rec.status="CART_PREPARED";rec.replacement_dish_id=dish_id;rec.prepared_cart_version=user.cart_version;db.commit()
    return {"recovery":recovery_view(db,user,rec),"cart":snap}

def monitor(db,user):
    alerts=[]
    for o in db.scalars(select(Order).where(Order.user_id==user.id)):
        v=c.order_view(o)
        eta=max((x.get("delivery_eta_minutes",0) for x in o.items),default=0)
        if v["status"]=="CANCELLED" or (v["status"]!="DELIVERED" and now()-o.created_at>eta*60):
            alerts.append({"order_id":o.id,"status":v["status"],"reason":"cancelled" if v["status"]=="CANCELLED" else "delayed"})
    return {"alerts":alerts}

def prepare_feast_cart(db,user,fid):
    f=find_feast(db,user,fid)
    if f.owner_id!=user.id: c.fail("FORBIDDEN","Only group owner may prepare checkout",403)
    if not f.selections or set(f.selections)!=set(f.members):
        c.fail("GROUP_INCOMPLETE","Every member must select a dish")
    if c.cart_snapshot(db,user)["items"]: c.fail("CART_NOT_EMPTY","Review or clear your current cart first")
    counts={};total=0;profiles={}
    for mid,choice in f.selections.items():
        member_user=db.get(User,mid)
        dish=db.get(Dish,choice["id"])
        if not member_user or not dish: c.fail("GROUP_CHANGED","A group selection is unavailable")
        profiles[mid] = c.feast_profile(member_user)
        r=db.get(Restaurant,dish.restaurant_id)
        c.check_dish(member_user,r,dish);c.check_dish(user,r,dish);c.check_rules(db,user,r,dish)
        if c.rupees(dish.price_paise)!=choice["price"]:c.fail("PRICE_CHANGED","A selected dish price changed")
        counts[dish.id]=counts.get(dish.id,0)+choice["quantity"]
        total+=dish.price_paise*choice["quantity"]
    if total>f.budget_paise:c.fail("GROUP_BUDGET","Group total exceeds budget")
    for did,n in counts.items():
        if n>99:c.fail("QUANTITY_LIMIT","Maximum quantity is 99")
        db.add(CartItem(user_id=user.id,dish_id=did,quantity=n))
    db.merge(FeastCart(user_id=user.id, feast_id=f.id,
                       snapshot={"id": f.id, "profiles": profiles, "selections": f.selections}))
    user.cart_version+=1;db.flush()
    snap=c.cart_snapshot(db,user,validate=True);db.commit()
    return snap
