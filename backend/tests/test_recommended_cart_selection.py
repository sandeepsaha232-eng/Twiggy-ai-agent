import asyncio

from app.agent import select_recommended_cart
from test_adversarial_chat import chat
from test_commerce import auth, context


class CartGateway:
    def __init__(self):
        self.calls = []

    async def call(self, name, **kwargs):
        self.calls.append((name, kwargs))
        return {"total": 206, "items": kwargs["items"]}


CHOICES = [
    {"id": "dish-a", "name": "Paneer Bowl", "price": 103},
    {"id": "dish-b", "name": "Rice Bowl", "price": 80},
    {"id": "dish-c", "name": "Paneer Tikka", "price": 150},
]


def test_top_and_cheapest_use_displayed_ids_without_checkout():
    gateway = CartGateway()
    reply, cart = asyncio.run(select_recommended_cart(gateway, "Add the top 2", {"suggested": CHOICES}))
    assert gateway.calls == [("add_cart_items", {"items": [
        {"dish_id": "dish-a", "quantity": 1}, {"dish_id": "dish-b", "quantity": 1},
    ]})]
    assert cart["items"] and "cart total" in reply
    gateway.calls.clear()
    asyncio.run(select_recommended_cart(gateway, "get me the cheapest", {"suggested": CHOICES}))
    assert gateway.calls == [("add_cart_items", {"items": [{"dish_id": "dish-b", "quantity": 1}]})]


def test_ambiguous_name_asks_before_adding():
    gateway = CartGateway()
    reply, cart = asyncio.run(select_recommended_cart(gateway, "add that paneer", {"suggested": CHOICES}))
    assert "Which one" in reply and cart is None
    assert not gateway.calls


def test_unique_name_and_quantity():
    gateway = CartGateway()
    asyncio.run(select_recommended_cart(gateway, "add two rice", {"suggested": CHOICES}))
    assert gateway.calls == [("add_cart_items", {"items": [{"dish_id": "dish-b", "quantity": 2}]})]


def test_cart_selection_then_explicit_preview(chat):
    client, _, turn = chat
    headers = auth(client, budget=1000)
    found = turn(headers, "Find a vegetarian meal under ₹300")
    assert found["data"]["suggestions"]
    selected = turn(headers, "option 1")
    assert selected["pending"] is False
    assert selected["cart"]["items"]
    assert client.get("/api/orders", headers=headers).json()["orders"] == []
    preview = turn(headers, "Preview my cart.")
    assert preview["pending"] is True
    assert preview["data"]["items"] == selected["cart"]["items"]
    assert client.get("/api/orders", headers=headers).json()["orders"] == []
