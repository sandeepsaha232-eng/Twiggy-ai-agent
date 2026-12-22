"""Ranking fixtures where applying the criteria in the wrong order changes the winner."""

import pytest
from sqlalchemy import update

from app.models import Dish
from app.seed import load_catalogue
from test_adversarial_chat import chat
from test_adversarial_meal_plans import SPEC
from test_commerce import auth, context


@pytest.mark.parametrize("case_id,rows,winner", [
    ("ADV_023", [
        ("late-top", 5.0, 50, 25, "Rice", 4.7),
        ("top-costly", 4.9, 240, 15, "Thali", 4.9),
        ("top-cheapest", 4.9, 200, 16, "Dal", 4.8),
        ("low-cheap", 4.5, 100, 16, "Bowl", 4.5),
    ], "top-cheapest"),
    ("ADV_024", [
        ("closed", 4.9, 10, 1, "Dal", 4.9),
        ("ineligible", 4.9, 20, 2, "Chicken", 4.9),
        ("one", 4.9, 100, 18, "Dal", 4.9),
        ("two", 4.8, 110, 17, "Rice", 4.8),
        ("three", 4.1, 120, 9, "Thali", 4.1),
        ("four", 4.5, 130, 14, "Noodles", 4.5),
        ("five", 4.0, 140, 10, "Bowl", 4.0),
        ("six", 5.0, 150, 3, "Curry", 5.0),
    ], "three"),
    ("ADV_027", [
        ("ineligible", 4.9, 50, 10, "Chicken", 4.9),
        ("first", 4.8, 100, 8, "Dal Bowl", 4.8),
        ("duplicate", 4.7, 110, 10, "dal-bowl", 4.7),
        ("second", 4.9, 120, 10, "Veg Pizza", 4.9),
        ("third", 5.0, 140, 11, "Rice", 5.0),
    ], "second"),
    ("ADV_031", [
        ("minimum", 4.9, 100, 11, "Dal", 4.1),
        ("winner", 3.9, 120, 10, "Thali", 4.8),
        ("out-of-range", 5.0, 120.01, 13, "Rice", 5.0),
        ("runner-up", 4.8, 115, 9, "Curry", 4.7),
    ], "winner"),
    ("ADV_032", [
        ("slow-low-rated", 3.8, 75, 21, "Rice", 3.8),
        ("fast-low-rated", 3.6, 80, 11, "Dal", 3.6),
        ("tied", 4.5, 85, 11, "Salad", 4.5),
        ("eligible-cheapest", 4.2, 100, 10, "Bowl", 4.2),
        ("eligible-fastest", 4.5, 150, 3, "Thali", 4.5),
    ], "eligible-cheapest"),
], ids=["ADV_023", "ADV_024", "ADV_027", "ADV_031", "ADV_032"])
def test_case_specific_ranking(chat, case_id, rows, winner):
    client, factory, turn = chat
    headers = auth(client)
    with factory() as db:
        db.execute(update(Dish).values(available=False))
        load_catalogue(
            db,
            [{"id": dish, "name": f"Restaurant {dish}", "city": "Bengaluru", "cuisine": ["Indian"],
              "rating": rating, "is_open": dish != "closed", "distance_km": 1}
             for dish, rating, _, _, _, _ in rows],
            [{"id": dish, "restaurant_id": dish, "name": name, "diet": "nonveg" if dish == "ineligible" else "veg",
              "allergens": [], "rating": rating, "price": price, "prep_minutes": minutes, "spice_level": "medium"}
             for dish, _, price, minutes, name, rating in rows],
        )
    outcome = turn(headers, SPEC[case_id]["input"])
    assert [dish["id"] for dish in outcome["data"]["suggestions"]] == [winner]
    assert outcome["cart"]["items"] == []
    assert client.get("/api/orders", headers=headers).json()["orders"] == []
