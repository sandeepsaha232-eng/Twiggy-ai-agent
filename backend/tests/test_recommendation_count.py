"""Recommendation counts are applied to ranked dish cards, not restaurant offers."""

import pytest
from sqlalchemy import update

from app import agent
from app.models import Dish
from app.seed import load_catalogue
from test_adversarial_chat import chat
from test_commerce import auth, context


def seed_count_catalogue(factory):
    restaurants = [
        {"id": "count-r1", "name": "Dosa House One", "city": "Bengaluru", "cuisine": ["South Indian"],
         "rating": 4.6, "is_open": True, "distance_km": 1},
        {"id": "count-r2", "name": "Dosa House Two", "city": "Bengaluru", "cuisine": ["South Indian"],
         "rating": 4.5, "is_open": True, "distance_km": 2},
        {"id": "count-r3", "name": "Paneer House", "city": "Bengaluru", "cuisine": ["North Indian"],
         "rating": 4.3, "is_open": True, "distance_km": 3},
        {"id": "count-r4", "name": "Thali House", "city": "Bengaluru", "cuisine": ["Indian"],
         "rating": 4.2, "is_open": True, "distance_km": 4},
        {"id": "count-r5", "name": "Rice House", "city": "Bengaluru", "cuisine": ["Indian"],
         "rating": 4.1, "is_open": True, "distance_km": 5},
    ]
    dishes = [
        {"id": "count-dosa-one", "restaurant_id": "count-r1", "name": "Masala Dosa", "cuisine": "South Indian",
         "diet": "veg", "jain_friendly": False, "spice_level": "medium", "allergens": [],
         "price": 100, "prep_minutes": 10, "rating": 4.8},
        {"id": "count-dosa-two", "restaurant_id": "count-r2", "name": "Masala Dosa", "cuisine": "South Indian",
         "diet": "veg", "jain_friendly": False, "spice_level": "medium", "allergens": [],
         "price": 110, "prep_minutes": 12, "rating": 4.6},
        {"id": "count-paneer", "restaurant_id": "count-r3", "name": "Paneer Bowl", "cuisine": "North Indian",
         "diet": "veg", "jain_friendly": False, "spice_level": "medium", "allergens": ["milk"],
         "price": 150, "prep_minutes": 14, "rating": 4.5},
        {"id": "count-thali", "restaurant_id": "count-r4", "name": "Veg Thali", "cuisine": "Indian",
         "diet": "veg", "jain_friendly": True, "spice_level": "low", "allergens": [],
         "price": 220, "prep_minutes": 18, "rating": 4.4},
        {"id": "count-peanut-rice", "restaurant_id": "count-r5", "name": "Peanut Rice", "cuisine": "Indian",
         "diet": "veg", "jain_friendly": False, "spice_level": "medium", "allergens": ["peanuts"],
         "price": 90, "prep_minutes": 9, "rating": 4.3},
    ]
    with factory() as db:
        db.execute(update(Dish).values(available=False))
        load_catalogue(db, restaurants, dishes)


@pytest.mark.parametrize("message", [
    "Show me only 3 foods.",
    "Mujhe sirf teen foods dikhao.",
], ids=["english", "hinglish"])
def test_requested_count_counts_distinct_dish_cards_and_keeps_restaurant_offers(chat, message):
    client, factory, turn = chat
    seed_count_catalogue(factory)
    outcome = turn(auth(client, allergens=[]), message)
    assert outcome["cart"]["items"] == []
    assert outcome["data"]["distinct_count"] == 3
    groups = agent.group_recommendations(outcome["data"]["suggestions"])
    assert len(groups) == 3
    dosa = next(group for group in groups if group[0]["name"] == "Masala Dosa")
    assert {dish["id"] for dish in dosa} == {"count-dosa-one", "count-dosa-two"}
    assert "3 distinct dishes" in outcome["reply"]
    assert "Masala Dosa" in outcome["reply"]
    assert "Restaurant alternatives are inside each dish’s options." in outcome["reply"]
    assert all(group[0]["name"] in outcome["reply"] for group in groups)


def test_count_is_applied_after_budget_and_allergen_filters_and_explains_shortfall(chat):
    client, factory, turn = chat
    seed_count_catalogue(factory)
    outcome = turn(auth(client, allergens=[]), "Show me only 3 foods without peanuts under ₹120.")
    assert outcome["cart"]["items"] == []
    groups = agent.group_recommendations(outcome["data"]["suggestions"])
    assert len(groups) == 1
    assert {dish["id"] for dish in groups[0]} == {"count-dosa-one", "count-dosa-two"}
    assert outcome["data"]["distinct_count"] == 1
    assert "only 1 distinct dish" in outcome["reply"]
    assert "out of 3 requested" in outcome["reply"]
    assert "Masala Dosa" in outcome["reply"]


@pytest.mark.parametrize(("message", "expected"), [
    ("only 3 foods", 3), ("3 dishes only", 3), ("sirf do dishes dikhao", 2),
    ("add 3 dishes", None), ("order 3 dishes", None),
])
def test_recommendation_count_parser_does_not_capture_cart_quantities(message, expected):
    assert agent.recommendation_count(message) == expected
