from app.models import CouponStock
from test_adversarial_chat import chat
from test_commerce import add, auth, context


def test_cart_coupon_changes_require_a_fresh_checkout_preview(context):
    client, factory = context
    headers = auth(client, budget=900)
    assert add(client, headers, quantity=2).status_code == 200
    path = "/api/cart/coupon"

    def preview():
        response = client.post("/api/orders/preview", headers=headers)
        assert response.status_code == 200
        return response.json()

    original = preview()
    invalid = client.put(path, headers=headers, json={"code": "NOT-A-COUPON"})
    assert invalid.status_code == 400
    assert invalid.json()["detail"]["code"] == "INVALID_COUPON"

    with factory() as db:
        db.add(CouponStock(code="FEAST50", remaining=0))
        db.commit()
    exhausted = client.put(path, headers=headers, json={"code": "FEAST50"})
    assert exhausted.status_code == 400
    assert exhausted.json()["detail"]["code"] == "INVALID_COUPON"

    applied = client.put(path, headers=headers, json={"code": "genie10"})
    assert applied.status_code == 200
    quoted = applied.json()
    assert quoted["coupon"] == "GENIE10"
    assert quoted["discount"] > 0
    assert quoted["total"] < original["total"]
    stale = client.post("/api/orders", headers=headers,
                        json={"confirmation_id": original["confirmation_id"]})
    assert stale.status_code == 409
    discounted_preview = preview()
    assert discounted_preview["total"] == quoted["total"]
    assert discounted_preview["discount"] == quoted["discount"]

    removed = client.put(path, headers=headers, json={"code": None})
    assert removed.status_code == 200
    assert removed.json()["coupon"] is None
    assert removed.json()["discount"] == 0
    assert removed.json()["total"] == original["total"]

    applied = client.put(path, headers=headers, json={"code": "GENIE10"})
    assert applied.status_code == 200
    fresh = preview()
    assert client.get("/api/orders", headers=headers).json()["orders"] == []
    order = client.post("/api/orders", headers=headers,
                        json={"confirmation_id": fresh["confirmation_id"]})
    assert order.status_code == 201
    assert order.json()["total"] == fresh["total"] == applied.json()["total"]


def test_genie_coupon_actions_do_not_approve_checkout(chat, monkeypatch):
    client, _, turn = chat
    headers = auth(client, budget=900)
    assert add(client, headers, quantity=2).status_code == 200
    # The coupon paths must remain deterministic even with a hosted model configured.
    monkeypatch.setenv("LLM_API_KEY", "unused-synthetic-test-key")
    offers = turn(headers, "Show coupons")
    assert {row["code"] for row in offers["data"]["offers"]} >= {"GENIE10", "FEAST50"}

    quote = turn(headers, "Find the maximum discount without increasing the total")
    code = quote["data"]["coupon"]
    assert code
    assert quote["cart"]["coupon"] is None
    applied = turn(headers, f"Apply quoted coupon {code}")
    assert applied["pending"]
    assert applied["data"]["coupon"] == code
    assert applied["data"]["total"] == applied["cart"]["total"]
    assert client.get("/api/orders", headers=headers).json()["orders"] == []

    stale = turn(headers, f"Apply quoted coupon {code}")
    assert "no longer available" in stale["reply"]
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


def test_stripe_test_checkout_keeps_coupon_total(context, monkeypatch):
    from app import payments

    client, _ = context
    headers = auth(client, budget=900)
    assert add(client, headers, quantity=2).status_code == 200
    coupon = client.put("/api/cart/coupon", headers=headers, json={"code": "GENIE10"}).json()
    assert coupon["discount"] > 0

    monkeypatch.setenv("STRIPE_TEST_PAYMENTS", "true")
    preview = client.post("/api/orders/preview", headers=headers).json()
    assert preview["stripe_test_payment"] is True
    assert preview["total"] == coupon["total"]

    captured = []

    def record_checkout(db, user, confirmation_id, card, checkout_key):
        from app import commerce

        _, snapshot = commerce.approved_checkout(db, user, confirmation_id)
        captured.append((snapshot["coupon"], snapshot["discount"], snapshot["total"]))
        return {"status": "PAID", "test_mode": True}

    monkeypatch.setattr(payments, "start", record_checkout)
    base = {"confirmation_id": preview["confirmation_id"], "card": "success"}
    assert client.post("/api/payments/checkout", headers=headers, json=base).status_code == 422
    assert captured == []
    response = client.post("/api/payments/checkout", headers=headers, json=base | {"approved": True})
    assert response.status_code == 200
    assert captured == [("GENIE10", coupon["discount"], coupon["total"])]
