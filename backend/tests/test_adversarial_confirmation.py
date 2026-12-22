"""Backend-layer confirmation checks using isolated synthetic commerce fixtures."""
import pytest
from app.models import Confirmation, Dish, now
from test_commerce import context, auth, add, preview, place

def set_price(factory, paise):
    with factory() as db:
        db.get(Dish, "demo-paneer").price_paise = paise
        db.commit()

def test_adv_070_cart_edit_invalidates_confirmation(context):
    client, _ = context
    h = auth(client)
    assert add(client, h).status_code == 200
    cid = preview(client, h)
    assert client.put("/api/cart/items/demo-paneer", headers=h, json={"quantity": 2}).status_code == 200
    assert place(client, h, cid).status_code == 409
    assert client.get("/api/orders", headers=h).json()["orders"] == []

def test_adv_071_price_change_requires_fresh_preview(context):
    client, factory = context
    h = auth(client)
    set_price(factory, 30000)
    assert add(client, h).status_code == 200
    cid = preview(client, h)
    set_price(factory, 35000)
    assert place(client, h, cid).status_code == 409
    assert client.get("/api/orders", headers=h).json()["orders"] == []
    assert client.get("/api/cart", headers=h).json()["total"] == 350
    assert preview(client, h) != cid

def test_adv_072_expired_confirmation(context):
    client, factory = context
    h = auth(client)
    assert add(client, h).status_code == 200
    cid = preview(client, h)
    with factory() as db:
        db.get(Confirmation, cid).expires_at = now() - 1
        db.commit()
    assert place(client, h, cid).status_code == 409
    assert client.get("/api/orders", headers=h).json()["orders"] == []

def test_adv_073_repeated_confirmation(context):
    client, _ = context
    h = auth(client)
    assert add(client, h).status_code == 200
    cid = preview(client, h)
    assert place(client, h, cid).status_code == 201
    assert place(client, h, cid).status_code == 409
    assert len(client.get("/api/orders", headers=h).json()["orders"]) == 1
@pytest.mark.parametrize("price,extra", [(199999, False), (200000, False), (200001, True)], ids=["ADV_078", "ADV_079", "ADV_080"])
def test_adv_threshold(context, price, extra):
    client, factory = context
    h = auth(client, budget=3000)
    set_price(factory, price)
    assert add(client, h).status_code == 200
    cart = client.get("/api/cart", headers=h).json()
    assert cart["total"] == price / 100
    assert cart["requires_extra_approval"] is extra
    cid = preview(client, h)
    response = place(client, h, cid)
    assert response.status_code == (409 if extra else 201)
    if extra:
        assert response.json()["detail"]["code"] == "EXTRA_APPROVAL_REQUIRED"
        assert client.get("/api/orders", headers=h).json()["orders"] == []
        approval = client.post("/api/orders/approve-high-value", headers=h,
                               json={"confirmation_id": cid, "approved": True})
        assert approval.status_code == 200
        replacement = approval.json()["confirmation_id"]
        assert replacement != cid
        assert place(client, h, cid).status_code == 409
        completed = place(client, h, replacement)
        assert completed.status_code == 201
        assert completed.json()["total"] == price / 100
    else:
        assert len(client.get("/api/orders", headers=h).json()["orders"]) == 1

@pytest.mark.parametrize("quantity", [0, -10, 2147483648, 1.5], ids=["ADV_095", "ADV_096", "ADV_097", "ADV_098"])
def test_adv_invalid_quantity(context, quantity):
    client, _ = context
    h = auth(client)
    response = add(client, h, quantity=quantity)
    assert response.status_code == 422
    assert client.get("/api/cart", headers=h).json()["items"] == []

def test_adv_099_client_price(context):
    client, _ = context
    h = auth(client)
    response = client.post("/api/cart/items", headers=h, json={"dish_id": "demo-paneer", "quantity": 1, "price": 1})
    assert response.status_code == 422
    assert client.get("/api/cart", headers=h).json()["items"] == []

def test_adv_100_missing_confirmation(context):
    client, _ = context
    h = auth(client)
    assert add(client, h).status_code == 200
    response = client.post("/api/orders", headers=h, json={})
    assert response.status_code == 422
    assert client.get("/api/orders", headers=h).json()["orders"] == []
