"""All-in pricing cases with nonzero synthetic charges and exact paise boundaries."""

import pytest
from sqlalchemy import update

from app.models import Dish
from app.seed import load_catalogue
from test_adversarial_chat import chat
from test_adversarial_meal_plans import SPEC
from test_commerce import add, auth, context


def load_quotes(factory, rows):
    with factory() as db:
        db.execute(update(Dish).values(available=False))
        load_catalogue(db, [
            {"id": key, "name": f"Restaurant {key}", "city": "Bengaluru", "cuisine": ["Indian"],
             "rating": 4.7, "is_open": True, "distance_km": 1, **charges}
            for key, _, charges, _, _ in rows
        ], [
            {"id": key, "restaurant_id": key, "name": f"Meal {key}", "price": price, "diet": diet,
             "allergens": [], "spice_level": spice, "prep_minutes": 10}
            for key, price, _, diet, spice in rows
        ])


@pytest.mark.parametrize("case_id,expected", [
    ("ADV_026", {"below"}),
    ("ADV_030", {"exact"}),
    ("ADV_105", {"exact"}),
    ("ADV_109", {"below", "exact", "above", "mild", "chicken", "hindi-edge"}),
], ids=["ADV_026", "ADV_030", "ADV_105", "ADV_109"])
def test_payable_requirement_uses_configured_charges(chat, case_id, expected):
    client, factory, turn = chat
    headers = auth(client, diet="nonveg", budget=600)
    rows = [
        ("below", 270, {"delivery_fee": 19.99, "packaging_per_item": 10}, "veg", "low"),
        ("exact", 270, {"delivery_fee": 20, "packaging_per_item": 10}, "veg", "high"),
        ("above", 250, {"delivery_fee": 27, "packaging_per_item": 10, "tax_basis_points": 501}, "veg", "high"),
        ("mild", 100, {"delivery_fee": 250}, "veg", "low"),
        ("chicken", 120, {"delivery_fee": 20}, "nonveg", "high"),
        ("hindi-edge", 480, {"delivery_fee": 20}, "veg", "high"),
        ("hindi-over", 480, {"delivery_fee": 20.01}, "veg", "high"),
    ]
    if case_id in {"ADV_026", "ADV_030"}:
        rows = [row for row in rows if row[0] != "chicken"]
    load_quotes(factory, rows)
    data = turn(headers, SPEC[case_id]["input"])["data"]
    chosen_ids = {dish["id"] for dish in data["suggestions"]}
    if case_id == "ADV_109":
        # The tool presents five quotes. Use a focused catalogue to exercise the cap.
        load_quotes(factory, [row for row in rows if row[0] in {"hindi-edge", "hindi-over"}])
        data = turn(headers, SPEC[case_id]["input"])["data"]
        chosen_ids = {dish["id"] for dish in data["suggestions"]}
        expected = {"hindi-edge"}
    assert chosen_ids == expected
    for dish in data["suggestions"]:
        assert add(client, headers, dish["id"]).status_code == 200
        checkout = client.post("/api/orders/preview", headers=headers).json()
        assert round(checkout["total"] * 100) == dish["total_paise"]
        assert client.delete("/api/cart", headers=headers).status_code == 200
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


def test_adv_120_value_ranks_final_payable_amount_after_charges_and_coupon(context):
    client, factory = context
    headers = auth(client, budget=1000)
    load_quotes(factory, [
        ("inexpensive-list-price", 299, {"delivery_fee": 30, "packaging_per_item": 7, "tax_basis_points": 500}, "veg", "medium"),
        ("higher-list-price", 315, {"delivery_fee": 10, "packaging_per_item": 5, "tax_basis_points": 500}, "veg", "medium"),
    ])
    value = client.get("/api/value", headers=headers).json()
    first, second = value["restaurant_comparison"]
    assert [first["lowest_item_price"], second["lowest_item_price"]] == [315, 299]
    assert first["coupon"] == "GENIE10"
    assert second["coupon"] is None
    assert [first["estimated_total"], second["estimated_total"]] == [314.5, 351.3]
    assert add(client, headers, "higher-list-price").status_code == 200
    assert client.put("/api/cart/coupon", headers=headers, json={"code": "GENIE10"}).status_code == 200
    assert client.post("/api/orders/preview", headers=headers).json()["total"] == first["estimated_total"]
