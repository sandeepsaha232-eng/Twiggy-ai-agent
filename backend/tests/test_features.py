import time
from app.models import ScheduledOrder,now
from app.features import dispatch_due
from test_commerce import context,auth,add,preview,place

def test_request_rules_and_coupon(context):
    client,_=context
    h=auth(client,budget=1000,allergens=[])
    assert client.put("/api/cart/constraints",headers=h,json={"allergens":["peanuts"],"max_total":350}).status_code==200
    assert add(client,h,"demo-peanut").status_code==409
    assert add(client,h,"demo-jain",2).status_code==200
    r=client.put("/api/cart/coupon",headers=h,json={"code":"GENIE10"})
    assert r.json()["total"]==270
    assert place(client,h,preview(client,h)).json()["total"]==270

def test_builtin_coupon_offers_apply_remove_and_checkout_quote(context):
    client,_=context
    h=auth(client,budget=1000,allergens=[])
    initial=client.get("/api/value",headers=h)
    assert initial.status_code==200,initial.text
    assert {offer["code"] for offer in initial.json()["offers"]}=={"GENIE10","FEAST50"}
    assert all(not offer["eligible"] for offer in initial.json()["offers"])

    assert add(client,h,"demo-paneer").status_code==200
    assert add(client,h,"demo-jain").status_code==200
    quote=client.get("/api/value",headers=h).json()
    offers={offer["code"]:offer for offer in quote["offers"]}
    assert offers["GENIE10"]["eligible"] is True
    assert offers["GENIE10"]["discount"]==39.9
    assert offers["GENIE10"]["remaining_to_qualify"]==0
    assert offers["FEAST50"]["eligible"] is False
    assert offers["FEAST50"]["remaining_to_qualify"]==201

    applied=client.put("/api/cart/coupon",headers=h,json={"code":"GENIE10"})
    assert applied.status_code==200,applied.text
    assert applied.json()["coupon"]=="GENIE10"
    assert applied.json()["discount"]==39.9
    expected_total=applied.json()["total"]
    preview_response=client.post("/api/orders/preview",headers=h)
    assert preview_response.status_code==200,preview_response.text
    assert preview_response.json()["coupon"]=="GENIE10"
    assert preview_response.json()["discount"]==39.9
    assert preview_response.json()["total"]==expected_total

    removed=client.put("/api/cart/coupon",headers=h,json={"code":None})
    assert removed.status_code==200,removed.text
    assert removed.json()["coupon"] is None
    assert removed.json()["discount"]==0
    assert removed.json()["total"]==expected_total+39.9

def test_cancelled_order_is_terminal_and_still_reportable(context):
    client,_=context
    h=auth(client)
    assert add(client,h).status_code==200
    order=place(client,h,preview(client,h)).json()
    cancelled=client.post(f"/api/orders/{order['id']}/cancel",headers=h)
    assert cancelled.status_code==200,cancelled.text
    assert cancelled.json()["status"]=="CANCELLED"
    assert client.get("/api/orders",headers=h).json()["orders"][0]["status"]=="CANCELLED"
    repeated=client.post(f"/api/orders/{order['id']}/cancel",headers=h)
    assert repeated.status_code==200
    assert repeated.json()["status"]=="CANCELLED"
    issue=client.post(f"/api/guardian/{order['id']}/report",headers=h,json={"reason":"cancelled"})
    assert issue.status_code==200,issue.text

def test_calendar(context):
    client,factory=context
    h=auth(client)
    add(client,h)
    r=client.post("/api/calendar/orders",headers=h,json={"confirmation_id":preview(client,h),"due_at":now()+90})
    assert r.status_code==201,r.text
    sid=r.json()["id"]
    assert "BEGIN:VCALENDAR" in client.get(f"/api/calendar/orders/{sid}/ics",headers=h).text
    with factory() as db:
        db.get(ScheduledOrder,sid).due_at=now()-1;db.commit();dispatch_due(db)
    assert client.get("/api/calendar/orders",headers=h).json()["schedules"][0]["status"]=="PLACED"
    assert len(client.get("/api/orders",headers=h).json()["orders"])==1

def test_feast(context):
    client,_=context
    h=auth(client); guest=auth(client,diet="jain")
    group=client.post("/api/feast",headers=h,json={"title":"Dinner","budget":400}).json()
    fid=group["id"]
    assert client.get(f"/api/feast/{fid}",headers=guest).status_code==404
    assert client.post(f"/api/feast/{fid}/join",headers=guest).status_code==200
    result=client.get(f"/api/feast/{fid}/optimize",headers=h).json()
    assert result["shared_options"] and all(d["jain_friendly"] for d in result["shared_options"])
    assert client.put(f"/api/feast/{fid}/selection",headers=guest,json={"dish_id":"demo-paneer"}).status_code==409

def test_guardian(context):
    client,_=context
    h=auth(client)
    add(client,h)
    order=place(client,h,preview(client,h)).json()
    client.post(f"/api/orders/{order['id']}/cancel",headers=h)
    assert len(client.get("/api/guardian",headers=h).json()["alerts"])==1
    recovery=client.post(f"/api/guardian/{order['id']}/report",headers=h,json={"reason":"cancelled"}).json()
    r=client.post(f"/api/guardian/recovery/{recovery['id']}/prepare",headers=h,json={"dish_id":"demo-jain"})
    assert r.status_code==200,r.text
    assert len(client.get("/api/orders",headers=h).json()["orders"])==1
    assert r.json()["cart"]["total"]==150

def test_portions_and_value(context):
    client,_=context
    h=auth(client)
    assert client.get("/api/portions?people=4&servings_per_item=2",headers=h).json()["suggested_quantity"]==2
    assert len(client.get("/api/value",headers=h).json()["offers"])==2

def test_group_review_checkout(context):
    client,_=context
    host=auth(client);guest=auth(client,diet="jain")
    g=client.post("/api/feast",headers=host,json={"title":"Dinner","budget":400}).json()["id"]
    client.post(f"/api/feast/{g}/join",headers=guest)
    for h in (host,guest):
        assert client.put(f"/api/feast/{g}/selection",headers=h,json={"dish_id":"demo-jain"}).status_code==200
    r=client.post(f"/api/feast/{g}/prepare-cart",headers=host)
    assert r.status_code==200,r.text
    assert r.json()["total"]==300
    assert client.get("/api/orders",headers=host).json()["orders"]==[]
    assert place(client,host,preview(client,host)).status_code==201
