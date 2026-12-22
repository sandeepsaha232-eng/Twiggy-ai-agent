"""Clock and availability fixtures for Calendar and Guardian."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from app import features
from app.models import Order, Restaurant, ScheduledOrder, now
from app.seed import load_catalogue
from test_commerce import add, auth, context, place, preview


def test_adv_113_delayed_order_at_closed_restaurant_offers_recovery(context, monkeypatch):
    client, factory = context
    monkeypatch.setenv("ORDER_STAGE_SECONDS", "3600")
    headers = auth(client)
    assert add(client, headers).status_code == 200
    order = place(client, headers, preview(client, headers)).json()
    with factory() as db:
        db.get(Order, order["id"]).created_at = now() - (21 + 45) * 60
        db.get(Restaurant, "demo-r1").is_open = False
        load_catalogue(db, [
            {"id": "recovery-open", "name": "Available restaurant", "city": "Bengaluru",
             "is_open": True, "cuisine": ["Indian"], "rating": 4.3, "distance_km": 1},
        ], [{"id": "recovery-rice", "restaurant_id": "recovery-open", "name": "Safe rice",
             "diet": "veg", "allergens": [], "spice_level": "low", "price": 180, "prep_minutes": 8}])
    alerts = client.get("/api/guardian", headers=headers).json()["alerts"]
    assert alerts[0]["order_id"] == order["id"]
    assert alerts[0]["reason"] == "delayed"
    response = client.post(f"/api/guardian/{order['id']}/report", headers=headers, json={"reason": "unavailable"})
    recovery = response.json()
    assert [dish["id"] for dish in recovery["suggestions"]] == ["recovery-rice"]
    assert "No automatic charges" in recovery["policy"]
    assert client.get("/api/cart", headers=headers).json()["items"] == []
    assert [item["id"] for item in client.get("/api/orders", headers=headers).json()["orders"]] == [order["id"]]


def test_adv_118_local_schedule_rolls_delivery_into_next_day(context, monkeypatch):
    client, factory = context
    headers = auth(client)
    zone = ZoneInfo("Asia/Kolkata")
    dispatch_day = datetime.now(zone).date() + timedelta(days=2)
    dispatch_local = datetime.combine(dispatch_day, time(23, 55), zone)
    delivery_local = dispatch_local + timedelta(minutes=21)
    assert delivery_local.date() == dispatch_day + timedelta(days=1)

    assert add(client, headers).status_code == 200
    response = client.post("/api/calendar/orders", headers=headers, json={
        "confirmation_id": preview(client, headers),
        "delivery_local": delivery_local.replace(tzinfo=None).isoformat(),
        "timezone": zone.key,
    })
    assert response.status_code == 201, response.text
    scheduled = response.json()
    assert scheduled["due_at"] == int(dispatch_local.timestamp())
    assert scheduled["delivery_at"] == int(delivery_local.timestamp())
    ics = client.get(f"/api/calendar/orders/{scheduled['id']}/ics", headers=headers).text
    assert "DTSTART:" + delivery_local.astimezone(ZoneInfo("UTC")).strftime("%Y%m%dT%H%M%SZ") in ics
    with factory() as db:
        assert features.dispatch_due(db) == 0
    monkeypatch.setattr(features, "now", lambda: scheduled["due_at"])
    with factory() as db:
        assert features.dispatch_due(db) == 1
    result = client.get("/api/calendar/orders", headers=headers).json()["schedules"][0]
    assert result["status"] == "PLACED"
    assert result["order_id"]


def test_adv_119_unavailable_schedule_persists_alternatives_for_review(context):
    client, factory = context
    headers = auth(client)
    assert add(client, headers).status_code == 200
    scheduled = client.post("/api/calendar/orders", headers=headers, json={
        "confirmation_id": preview(client, headers), "due_at": now() + 120,
    }).json()
    with factory() as db:
        db.get(ScheduledOrder, scheduled["id"]).due_at = now() - 1
        db.get(Restaurant, "demo-r1").is_open = False
        load_catalogue(db, [
            {"id": "calendar-open", "name": "Available restaurant", "city": "Bengaluru", "is_open": True,
             "cuisine": ["Indian"], "rating": 4.3, "distance_km": 1},
        ], [{"id": "calendar-rice", "restaurant_id": "calendar-open", "name": "Safe rice",
             "diet": "veg", "allergens": [], "spice_level": "low", "price": 180, "prep_minutes": 8}])
        assert features.dispatch_due(db) == 1
        assert features.dispatch_due(db) == 0
    alert = client.get("/api/calendar/orders", headers=headers).json()["schedules"][0]
    assert alert["status"] == "NEEDS_REVIEW"
    assert "closed" in alert["reason"]
    assert [option["id"] for option in alert["alternatives"]] == ["calendar-rice"]
    assert alert["order_id"] is None
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


def test_adv_114_original_delivery_blocks_prepared_replacement(context, monkeypatch):
    from app import commerce

    client, factory = context
    headers = auth(client)
    monkeypatch.setenv("ORDER_STAGE_SECONDS", "60")
    moment = now()
    monkeypatch.setattr(commerce, "now", lambda: moment)
    assert add(client, headers).status_code == 200
    order = place(client, headers, preview(client, headers)).json()
    with factory() as db:
        db.get(Order, order["id"]).created_at = moment - 180
        db.commit()
    assert client.get(f"/api/orders/{order['id']}", headers=headers).json()["status"] == "OUT_FOR_DELIVERY"
    report = client.post(f"/api/guardian/{order['id']}/report", headers=headers, json={"reason": "delayed"}).json()
    prepared = client.post(f"/api/guardian/recovery/{report['id']}/prepare", headers=headers,
                           json={"dish_id": "demo-jain"})
    assert prepared.status_code == 200
    approval = preview(client, headers)
    moment += 60
    assert client.get(f"/api/orders/{order['id']}", headers=headers).json()["status"] == "DELIVERED"
    replacement = place(client, headers, approval)
    assert replacement.status_code == 409
    assert replacement.json()["detail"]["code"] == "ORIGINAL_ORDER_ACTIVE"
    assert [(o["id"], o["status"]) for o in client.get("/api/orders", headers=headers).json()["orders"]] == [
        (order["id"], "DELIVERED")
    ]
