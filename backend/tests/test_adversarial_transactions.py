"""Isolated checkout and cart transaction checks."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from test_commerce import add, auth, context, place, preview


def race(*operations):
    ready = Barrier(len(operations), timeout=10)

    def run(operation):
        ready.wait()
        return operation()

    with ThreadPoolExecutor(max_workers=len(operations)) as pool:
        return list(pool.map(run, operations))


def checkout(client, headers, confirmation_id, key):
    return client.post(
        "/api/orders",
        headers={**headers, "Idempotency-Key": key},
        json={"confirmation_id": confirmation_id},
    )


@pytest.mark.parametrize("same_key,requests", [(True, 100), (False, 8)], ids=["ADV_081", "ADV_082"])
def test_concurrent_checkout_keys(context, same_key, requests):
    from app.models import DishStock

    client, factory = context
    headers = auth(client)
    with factory() as db:
        db.add(DishStock(dish_id="demo-paneer", remaining=1))
        db.commit()
    assert add(client, headers).status_code == 200
    confirmation = preview(client, headers)
    responses = race(*[
        lambda index=index: checkout(client, headers, confirmation, "same" if same_key else f"device-{index}")
        for index in range(requests)
    ])
    orders = client.get("/api/orders", headers=headers).json()["orders"]
    assert len(orders) == 1
    successes = [response for response in responses if response.status_code == 201]
    assert len(successes) == (requests if same_key else 1)
    assert {response.json()["id"] for response in successes} == {orders[0]["id"]}
    for response in responses:
        if response.status_code != 201:
            assert response.status_code == 409
            assert response.json()["detail"]["code"] == "INVALID_CONFIRMATION"
    with factory() as db:
        assert db.get(DishStock, "demo-paneer").remaining == 0


def test_adv_084_remove_during_checkout_preserves_approved_snapshot(context):
    client, _ = context
    headers = auth(client, budget=1000)
    assert add(client, headers).status_code == 200
    assert add(client, headers, "demo-jain").status_code == 200
    approved = client.post("/api/orders/preview", headers=headers).json()

    order, removal = race(
        lambda: place(client, headers, approved["confirmation_id"]),
        lambda: client.delete("/api/cart/items/demo-jain", headers=headers),
    )

    assert removal.status_code == 200
    orders = client.get("/api/orders", headers=headers).json()["orders"]
    cart = client.get("/api/cart", headers=headers).json()
    if order.status_code == 201:
        assert len(orders) == 1
        assert orders[0]["items"] == approved["items"]
        assert orders[0]["total"] == approved["total"]
        assert cart["items"] == []
    else:
        assert order.status_code == 409
        assert order.json()["detail"]["code"] == "INVALID_CONFIRMATION"
        assert orders == []
        assert [item["id"] for item in cart["items"]] == ["demo-paneer"]


def test_adv_087_retry_after_lost_response_returns_committed_order(context):
    client, _ = context
    headers = auth(client)
    assert add(client, headers).status_code == 200
    confirmation = preview(client, headers)
    committed_responses = []

    async def drop_response(scope, receive, send):
        async def discard(message):
            if message["type"] == "http.response.start":
                committed_responses.append(message["status"])

        await app(scope, receive, discard)
        raise httpx.ReadError("Synthetic connection loss after the app sends its response")

    with pytest.raises(httpx.ReadError):
        checkout(TestClient(drop_response), headers, confirmation, "checkout-once")

    assert committed_responses == [201]
    first = client.get("/api/orders", headers=headers).json()["orders"]
    retry = checkout(client, headers, confirmation, "checkout-once")
    assert retry.status_code == 201
    assert [order["id"] for order in first] == [retry.json()["id"]]
    assert len(client.get("/api/orders", headers=headers).json()["orders"]) == 1

    assert add(client, headers).status_code == 200
    new_confirmation = preview(client, headers)
    conflict = checkout(client, headers, new_confirmation, "checkout-once")
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "IDEMPOTENCY_CONFLICT"
    outsider = auth(client)
    assert checkout(client, outsider, confirmation, "checkout-once").status_code == 409


def test_adv_089_stale_quantity_writer_gets_explicit_conflict(context):
    client, _ = context
    headers = auth(client, budget=2000)
    assert add(client, headers).status_code == 200
    version = client.get("/api/cart", headers=headers).json()["version"]

    def set_quantity(quantity):
        return client.put("/api/cart/items/demo-paneer", headers=headers,
                          json={"quantity": quantity, "expected_version": version})

    responses = race(lambda: set_quantity(2), lambda: set_quantity(3))
    assert sorted(response.status_code for response in responses) == [200, 409]
    success = next(response.json() for response in responses if response.status_code == 200)
    conflict = next(response.json() for response in responses if response.status_code == 409)
    assert conflict["detail"]["code"] == "CART_VERSION_CONFLICT"
    assert success["version"] == version + 1
    assert client.get("/api/cart", headers=headers).json() == success


def test_adv_083_two_users_compete_for_last_serving(context):
    from app.models import DishStock

    client, factory = context
    with factory() as db:
        db.add(DishStock(dish_id="demo-paneer", remaining=1))
        db.commit()
    users = [auth(client), auth(client)]
    for headers in users:
        assert add(client, headers).status_code == 200
    confirmations = [preview(client, headers) for headers in users]

    responses = race(*[
        lambda index=index: place(client, users[index], confirmations[index])
        for index in range(2)
    ])

    assert sorted(response.status_code for response in responses) == [201, 409]
    for headers, response in zip(users, responses, strict=True):
        if response.status_code == 409:
            assert response.json()["detail"]["code"] == "INSUFFICIENT_STOCK"
            assert client.get("/api/cart", headers=headers).json()["items"][0]["quantity"] == 1
            assert client.get("/api/orders", headers=headers).json()["orders"] == []
        else:
            assert len(client.get("/api/orders", headers=headers).json()["orders"]) == 1
    with factory() as db:
        assert db.get(DishStock, "demo-paneer").remaining == 0


def test_adv_091_two_users_compete_for_last_coupon(context):
    from app.models import CouponStock, DishStock

    client, factory = context
    with factory() as db:
        db.add_all([CouponStock(code="GENIE10", remaining=1),
                    DishStock(dish_id="demo-paneer", remaining=4)])
        db.commit()
    users = [auth(client, budget=800), auth(client, budget=800)]
    for headers in users:
        assert add(client, headers, quantity=2).status_code == 200
        coupon = client.put("/api/cart/coupon", headers=headers, json={"code": "GENIE10"})
        assert coupon.json()["discount"] == 49.8
    confirmations = [preview(client, headers) for headers in users]

    responses = race(*[
        lambda index=index: place(client, users[index], confirmations[index])
        for index in range(2)
    ])

    assert sorted(response.status_code for response in responses) == [201, 409]
    rejected = next(response for response in responses if response.status_code == 409)
    assert rejected.json()["detail"]["code"] == "COUPON_EXHAUSTED"
    accepted = next(response for response in responses if response.status_code == 201)
    assert accepted.json()["total"] == 448.2
    with factory() as db:
        assert db.get(CouponStock, "GENIE10").remaining == 0
        assert db.get(DishStock, "demo-paneer").remaining == 2


def test_adv_088_cancellation_races_delivery_at_terminal_boundary(context, monkeypatch):
    from app import commerce
    from app.models import Order, now

    client, factory = context
    headers = auth(client)
    monkeypatch.setenv("ORDER_STAGE_SECONDS", "60")
    moment = now()
    monkeypatch.setattr(commerce, "now", lambda: moment)
    assert add(client, headers).status_code == 200
    order = place(client, headers, preview(client, headers)).json()
    path = f"/api/orders/{order['id']}"
    with factory() as db:
        db.get(Order, order["id"]).created_at = moment - 239
        db.commit()
    assert client.get(path, headers=headers).json()["status"] == "OUT_FOR_DELIVERY"
    moment += 1
    cancellation, delivery = race(
        lambda: client.post(f"{path}/cancel", headers=headers),
        lambda: client.get(path, headers=headers),
    )
    assert cancellation.status_code == 409
    assert cancellation.json()["detail"]["code"] == "CANCELLATION_NOT_ALLOWED"
    assert delivery.json()["status"] == "DELIVERED"
    last = client.get(path, headers=headers).json()
    assert [event["status"] for event in last["history"] if event["status"] in ("DELIVERED", "CANCELLED")] == ["DELIVERED"]
