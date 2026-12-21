"""Additional features. All consequential actions go through commerce validation."""
import math
from datetime import datetime, timezone
from sqlalchemy import select
from fastapi import HTTPException
from . import commerce as c
from .models import CartPolicy, CartItem, Dish, Restaurant, Order, ScheduledOrder, Feast, Recovery, User, now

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
    if code and code.upper() not in {"GENIE10","FEAST50"}:
        c.fail("INVALID_COUPON","Unknown synthetic promotional code",400)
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
    return {"subtotal":snap["subtotal"],"current_total":snap["total"],"delivery_fee":0,
            "fee_note":"Synthetic service has no delivery fee; real platform fees are not available.",
            "offers":[{"code":code,"discount":c.rupees(c.discount_for(subtotal,code)),
             "total":c.rupees(subtotal-c.discount_for(subtotal,code))} for code in ("GENIE10","FEAST50")],
            "restaurant_comparison":[{"restaurant_id":r["id"],"restaurant":r["name"],"lowest_item_price":r["min_price"],"delivery_fee":0,"estimated_total":r["min_price"]} for r in c.search_restaurants(db,user,limit=5)["restaurants"]]}

def portions(people, servings_per_item, appetite):
    multiplier={"light":0.75,"regular":1.0,"hearty":1.5}[appetite]
    return {"people":people,"servings_per_item":servings_per_item,"appetite":appetite,
            "suggested_quantity":max(1,math.ceil(people*multiplier/servings_per_item)),
            "note":"Approximate serving count, not nutritional advice; confirm the restaurant's portion size."}

def schedule(db,user,cid,due_at):
    if not now()+60 <= due_at <= now()+30*86400:
        c.fail("INVALID_SCHEDULE","Choose a time between one minute and 30 days ahead",400)
    confirmation,snapshot=c.valid_confirmation(db,user,cid)
    if snapshot["requires_extra_approval"] and not confirmation.high_value_approved:
        c.fail("EXTRA_APPROVAL_REQUIRED","Additional approval is required")
    record=ScheduledOrder(user_id=user.id,confirmation_id=cid,due_at=due_at,
        snapshot={**snapshot,"city":user.city,"address":user.address,"diet":user.diet,"allergens":user.allergens})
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
    return {"id":s.id,"due_at":s.due_at,"status":s.status,"snapshot":s.snapshot,"order_id":s.order_id,"reason":s.reason}

def owned_schedule(db,user,sid):
    s=db.scalar(select(ScheduledOrder).where(ScheduledOrder.user_id==user.id,ScheduledOrder.id==sid))
    if not s:
        c.fail("NOT_FOUND","Schedule not found",404)
    return s

def dispatch_due(db):
    if db.bind.dialect.name=="sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    records=db.scalars(select(ScheduledOrder).where(ScheduledOrder.status=="SCHEDULED",ScheduledOrder.due_at<=now()).with_for_update(skip_locked=True)).all()
    for s in records:
        user=db.scalar(select(User).where(User.id==s.user_id).with_for_update())
        snap=s.snapshot
        try:
            if not user or user.city!=snap["city"] or user.address!=snap["address"]:
                raise ValueError("Delivery address changed")
            subtotal=0
            rules=snap.get("rules",{})
            for item in snap["items"]:
                d=db.get(Dish,item["id"])
                if not d:
                    raise ValueError("Dish removed")
                r=db.get(Restaurant,d.restaurant_id)
                c.check_dish(user,r,d)
                if not c.dish_matches(user,r,d,diet=rules.get("diet"),allergens=rules.get("allergens"),max_eta=rules.get("max_eta")):
                    raise ValueError("Order requirements no longer match")
                if c.rupees(d.price_paise)!=item["price"]:
                    raise ValueError("Price changed")
                subtotal+=d.price_paise*item["quantity"]
            total=subtotal-c.discount_for(subtotal,snap.get("coupon"))
            if total!=c.paise(snap["total"]) or total>user.budget_paise:
                raise ValueError("Price or budget changed")
            order=Order(user_id=user.id,confirmation_id=s.confirmation_id,items=snap["items"],total_paise=total,city=user.city,address=user.address)
            db.add(order);db.flush()
            s.order_id=order.id;s.status="PLACED"
        except (ValueError,HTTPException) as e:
            # Infrastructure errors roll back rather than being swallowed.
            s.status="NEEDS_REVIEW";s.reason=str(e.detail if isinstance(e,HTTPException) else e)
    db.commit()
    return len(records)

def calendar_text(s):
    stamp=datetime.fromtimestamp(s.due_at,timezone.utc).strftime("%Y%m%dT%H%M%SZ")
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
    for r,d in db.execute(select(Restaurant,Dish).join(Dish,Dish.restaurant_id==Restaurant.id)):
        if r.city.casefold()!=f.city.casefold() or not r.is_open or not d.available:
            continue
        if all(m and not c.compatible(m,d) for m in actual):
            total=d.price_paise*len(actual)
            if total<=f.budget_paise:
                options.append({**c.dish_view(user,r,d),"quantity":len(actual),"group_total":c.rupees(total)})
    options.sort(key=lambda d:(d["group_total"],-d["rating"]))
    return {"group":feast_view(f),"shared_options":options[:10],"note":"Each participant can select separately; shared options satisfy all member profiles."}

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
    counts={};total=0
    for mid,choice in f.selections.items():
        member_user=db.get(User,mid)
        dish=db.get(Dish,choice["id"])
        if not member_user or not dish: c.fail("GROUP_CHANGED","A group selection is unavailable")
        r=db.get(Restaurant,dish.restaurant_id)
        c.check_dish(member_user,r,dish);c.check_dish(user,r,dish);c.check_rules(db,user,r,dish)
        if c.rupees(dish.price_paise)!=choice["price"]:c.fail("PRICE_CHANGED","A selected dish price changed")
        counts[dish.id]=counts.get(dish.id,0)+choice["quantity"]
        total+=dish.price_paise*choice["quantity"]
    if total>f.budget_paise:c.fail("GROUP_BUDGET","Group total exceeds budget")
    for did,n in counts.items():
        if n>99:c.fail("QUANTITY_LIMIT","Maximum quantity is 99")
        db.add(CartItem(user_id=user.id,dish_id=did,quantity=n))
    user.cart_version+=1;db.flush()
    snap=c.cart_snapshot(db,user,validate=True);db.commit()
    return snap
