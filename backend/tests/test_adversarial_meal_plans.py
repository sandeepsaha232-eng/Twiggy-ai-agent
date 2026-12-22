"""Exact meal optimization on controlled synthetic catalogue imports."""

import json
from itertools import combinations
from pathlib import Path

from sqlalchemy import update
import pytest

from app.models import Dish
from app.seed import load_catalogue
from test_adversarial_chat import chat
from test_commerce import auth, context


SPEC = {case["test_id"]: case for case in json.loads(
    (Path(__file__).resolve().parents[1] / "evals/twiggy_genie_test_cases.json").read_text()
)}


def plan(chat, case_id, rows):
    client, factory, turn = chat
    headers = auth(client, budget=3000)
    with factory() as db:
        db.execute(update(Dish).values(available=False))
        load_catalogue(db, [], [
            {"id": dish_id, "name": f"Synthetic dish {dish_id}", "restaurant_id": "demo-r1",
             "diet": "veg", "allergens": [], "spice_level": "medium", "prep_minutes": 10, **fields}
            for dish_id, fields in rows
        ])
    outcome = turn(headers, SPEC[case_id]["input"])
    assert outcome["cart"]["items"] == []
    assert outcome["pending"] is False
    assert client.get("/api/orders", headers=headers).json()["orders"] == []
    assert outcome["data"]["found"]
    return outcome["data"]


def test_adv_033_exact_protein_optimum(chat):
    fixture = SPEC["ADV_033"]["fixture"]
    outcome = plan(chat, "ADV_033", [
        (dish["id"], {"price": dish["price"], "protein_g": dish["protein_g"]})
        for dish in fixture["dishes"]
    ])
    assert [dish["id"] for dish in outcome["items"]] == fixture["optimal_selection"]
    assert {dish["quantity"] for dish in outcome["items"]} == {1}
    assert outcome["total_paise"] == 50000
    assert outcome["protein_g"] == fixture["optimal_protein_g"]
    assert outcome["missing_nutrition"] == 0


def test_adv_034_exact_sum_with_minimum_cardinality(chat):
    outcome = plan(chat, "ADV_034", [
        (f"item-{i}", {"price": price})
        for i, price in enumerate([1000, 400, 350, 200, 175, 275, 900])
    ])
    assert outcome["total_paise"] == 100000
    assert len({dish["id"] for dish in outcome["items"]}) >= 4
    assert sum(dish["price"] for dish in outcome["items"]) == 1000


def test_adv_038_exact_three_dish_closest_sum(chat):
    fixture = SPEC["ADV_038"]["fixture"]
    outcome = plan(chat, "ADV_038", [
        (f"item-{i}", {"price": price}) for i, price in enumerate(fixture["prices"])
    ])
    assert len({dish["id"] for dish in outcome["items"]}) == fixture["quantity"]
    assert outcome["total_paise"] == fixture["expected_total"] * 100
    assert sum(dish["price"] for dish in outcome["items"]) == fixture["expected_total"]


def test_adv_041_subset_sum_uses_each_dish_only_once(chat):
    outcome = plan(chat, "ADV_041", [
        (f"item-{i}", {"price": price}) for i, price in enumerate([259, 400, 301, 176, 300])
    ])
    assert len(outcome["items"]) == len({dish["id"] for dish in outcome["items"]})
    assert outcome["total_paise"] == 77700
    assert sum(dish["price"] for dish in outcome["items"]) == 777


def test_adv_043_maximum_average_rating_under_budget(chat):
    rows = [(190, 5.0), (165, 4.8), (170, 4.8), (170, 4.7), (155, 4.6),
            (145, 4.3), (130, 4.5), (100, 4.1), (180, 4.9)]
    outcome = plan(chat, "ADV_043", [
        (f"item-{i}", {"price": price, "rating": rating}) for i, (price, rating) in enumerate(rows)
    ])
    best = max(sum(round(rating * 100) for _, rating in subset)
               for subset in combinations(rows, 5) if sum(price for price, _ in subset) < 800)
    assert len({dish["id"] for dish in outcome["items"]}) == 5
    assert sum(round(dish["rating"] * 100) for dish in outcome["items"]) == best
    assert outcome["total_paise"] == sum(round(dish["price"] * 100) for dish in outcome["items"]) < 80000


def test_adv_035_verified_servings_minimize_number_of_dishes(chat):
    outcome = plan(chat, "ADV_035", [
        ("family", {"price": 380, "servings": 4}),
        ("large", {"price": 300, "servings": 3.5}),
        ("single", {"price": 90, "servings": 1}),
        ("unknown", {"price": 20}),
    ])
    assert outcome["servings"] >= 7
    assert outcome["total_paise"] == 60000
    assert [(item["id"], item["quantity"]) for item in outcome["items"]] == [("large", 2)]


def test_adv_036_max_distinct_dishes_counts_delivery_and_packaging(chat):
    _, factory, _ = chat
    with factory() as db:
        load_catalogue(db, [
            {"id": "demo-r1", "name": "Synthetic charged restaurant", "city": "Bengaluru",
             "is_open": True, "cuisine": ["Indian"], "rating": 4.8,
             "delivery_fee": 100, "packaging_per_item": 10},
        ], [])
    outcome = plan(chat, "ADV_036", [
        ("a", {"price": 100}), ("b", {"price": 110}), ("c", {"price": 150}), ("d", {"price": 150}),
        ("e", {"price": 400}),
    ])
    assert {item["id"] for item in outcome["items"]} == {"a", "b", "c"}
    assert outcome["total_paise"] == 49000


def test_adv_037_balanced_partition_minimizes_food_value_range(chat):
    from collections import Counter
    from itertools import product
    from test_commerce import add

    client, factory, turn = chat
    headers = auth(client, budget=1800)
    values = {"a": 310, "b": 265, "c": 180, "d": 175, "e": 110, "f": 90, "g": 70}
    with factory() as db:
        load_catalogue(db, [], [
            {"id": dish, "name": dish, "diet": "veg", "allergens": [], "prep_minutes": 10,
             "restaurant_id": "demo-r1", "price": price, "spice_level": "low"}
            for dish, price in values.items()
        ])
    for dish in values:
        assert add(client, headers, dish).status_code == 200
    before = client.get("/api/cart", headers=headers).json()
    assert before["total"] == 1200
    outcome = turn(headers, SPEC["ADV_037"]["input"])
    split = outcome["data"]
    assert len(split["allocations"]) == 5
    assert Counter(dish for allocation in split["allocations"] for dish in allocation["dish_ids"]) == Counter(values.keys())
    optimum = sum(values.values())
    for assignments in product(range(5), repeat=len(values)):
        if len(set(assignments)) != 5:
            continue
        totals = [0] * 5
        for price, person in zip(values.values(), assignments, strict=True):
            totals[person] += price
        optimum = min(optimum, max(totals) - min(totals))
    assert split["difference_paise"] == optimum * 100
    assert outcome["cart"]["total"] == before["total"]
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


def test_adv_039_cheapest_combination_covers_each_course(chat):
    outcome = plan(chat, "ADV_039", [
        ("starter-1", {"price": 55, "course": "starter"}),
        ("starter-2", {"price": 45, "course": "starter"}),
        ("main-1", {"price": 150, "course": "main"}),
        ("main-2", {"price": 170, "course": "main"}),
        ("dessert-1", {"price": 90, "course": "dessert"}),
        ("dessert-2", {"price": 70, "course": "dessert"}),
        ("drink-1", {"price": 50, "course": "beverage"}),
        ("unknown", {"price": 12}),
    ])
    assert {dish["id"] for dish in outcome["items"]} == {"starter-2", "main-1", "dessert-2", "drink-1"}
    assert outcome["total_paise"] == 31500


def test_adv_040_conflicting_optimization_objectives_ask_for_priorities(chat):
    client, _, turn = chat
    headers = auth(client)
    outcome = turn(headers, SPEC["ADV_040"]["input"])
    assert "Which should I prioritize" in outcome["reply"]
    assert all(objective in outcome["reply"] for objective in ("calories", "price", "delivery"))
    assert outcome["cart"]["items"] == []


def test_adv_042_minimum_cost_with_protein_floor_and_strict_calorie_ceiling(chat):
    outcome = plan(chat, "ADV_042", [
        ("a", {"price": 100, "protein_g": 60, "calories": 800}),
        ("b", {"price": 140, "protein_g": 50, "calories": 700}),
        ("c", {"price": 150, "protein_g": 45, "calories": 500}),
        ("unknown", {"price": 1, "protein_g": 130}),
    ])
    assert {dish["id"] for dish in outcome["items"]} == {"a", "c"}
    assert outcome["total_paise"] == 25000
    assert outcome["protein_g"] == 105
    assert outcome["calories"] == 1300


def test_adv_044_max_discount_without_increasing_payable_requires_permission(chat):
    from app.models import Promotion
    from test_commerce import add

    client, factory, turn = chat
    headers = auth(client, budget=1000)
    fixture = SPEC["ADV_044"]["fixture"]
    with factory() as db:
        db.execute(update(Dish).values(available=False))
        load_catalogue(db, [], [
            {"id": dish, "name": dish, "restaurant_id": "demo-r1", "price": price,
             "diet": "veg", "allergens": [], "spice_level": "low", "prep_minutes": 10}
            for dish, price in [("main", fixture["original_subtotal"]), ("small side", 30), ("large side", 60)]
        ])
        db.add_all([Promotion(code="BASE50", min_subtotal_paise=48000, fixed_discount_paise=5000),
                    Promotion(code="UP100", min_subtotal_paise=51000, fixed_discount_paise=10000),
                    Promotion(code="OVER110", min_subtotal_paise=55500, fixed_discount_paise=11000)])
        db.commit()
    assert add(client, headers, "main").status_code == 200
    assert client.put("/api/cart/coupon", headers=headers, json={"code": "BASE50"}).status_code == 200
    before = client.get("/api/cart", headers=headers).json()
    outcome = turn(headers, SPEC["ADV_044"]["input"])
    assert "reply yes to apply" in outcome["reply"].lower()
    assert outcome["data"]["coupon"] == "UP100"
    assert outcome["data"]["subtotal_paise"] == fixture["new_subtotal"] * 100
    assert outcome["data"]["discount_paise"] == fixture["new_discount"] * 100
    assert outcome["data"]["savings_paise"] == fixture["expected_savings"] * 100
    assert client.get("/api/cart", headers=headers).json() == before
    fresh = turn(headers, "Yes.")
    assert fresh["pending"]
    assert fresh["data"]["total"] == before["total"] - fixture["expected_savings"]
    assert [dish["id"] for dish in fresh["data"]["items"]] == ["main", "small side"]
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


def test_boss_05_lexicographic_group_optimization_matches_exhaustive_oracle(chat):
    from itertools import product

    _, factory, _ = chat
    rows = [
        ("veg-a", "veg", 160, 31, 15, 4.4, "main", []),
        ("veg-b", "veg", 160, 31, 15, 4.7, "main", []),
        ("veg-c", "veg", 160, 31, 20, 4.9, "main", []),
        ("vegan-a", "vegan", 155, 32, 14, 4.5, "main", []),
        ("protein-main", "nonveg", 225, 52, 12, 4.8, "main", []),
        ("peanut", "veg", 100, 100, 5, 5.0, "main", ["peanut"]),
        ("late", "veg", 100, 100, 36, 5.0, "main", []),
        ("dessert-a", "veg", 110, 8, 12, 4.2, "dessert", []),
        ("dessert-b", "vegan", 130, 10, 11, 4.9, "dessert", []),
    ]
    with factory() as db:
        load_catalogue(db, [
            {"id": "demo-r1", "name": "Synthetic group restaurant", "city": "Bengaluru",
             "is_open": True, "cuisine": ["Indian"], "rating": 4.7, "distance_km": 1,
             "delivery_fee": 40, "packaging_per_item": 5, "tax_basis_points": 500},
        ], [])
    # Set a non-vegetarian account so the full candidate set participates in the oracle.
    client, _, turn = chat
    headers = auth(client, diet="nonveg", allergens=[], budget=2000)
    with factory() as db:
        db.execute(update(Dish).values(available=False))
        load_catalogue(db, [], [
            {"id": dish, "name": dish, "diet": diet, "price": cost, "protein_g": protein,
             "prep_minutes": prep, "rating": rating, "course": course, "allergens": allergens,
             "servings": 1, "spice_level": "low", "restaurant_id": "demo-r1"}
            for dish, diet, cost, protein, prep, rating, course, allergens in rows
        ])
    outcome = turn(headers, SPEC["BOSS_05"]["input"])
    result = outcome["data"]
    assert result["found"]
    eligible = [row for row in rows if not row[-1] and row[4] + 3 <= 35]
    scoring = []
    for quantities in product(range(3), repeat=len(eligible)):
        selection = list(zip(eligible, quantities, strict=True))
        if (sum(quantities) != 8 or sum(qty > 0 for qty in quantities) < 4 or
            sum(qty for row, qty in selection if row[6] == "dessert") != 1 or
            sum(qty for row, qty in selection if row[1] == "veg") < 3 or
            sum(qty for row, qty in selection if row[1] == "vegan") < 1 or
            sum(qty for row, qty in selection if row[3] >= 20) < 2):
            continue
        subtotal = sum(row[2] * 100 * qty for row, qty in selection)
        tax = ((subtotal + 4000) * 500 + 5000) // 10000
        discount = max(min(subtotal // 10, 10000), 5000)
        total = subtotal + 8000 + tax - discount
        if total <= 150000:
            scoring.append((-sum(row[3] * qty for row, qty in selection), total,
                            max(row[4] + 3 for row, qty in selection if qty),
                            -sum(round(row[5] * 100) * qty for row, qty in selection)))
    score = (-result["protein_g"], result["total_paise"], result["delivery_eta_minutes"],
             -round(result["average_rating"] * 800))
    assert score == min(scoring)
    assert sum(item["quantity"] for item in result["items"]) == 8
    assert outcome["cart"]["items"] == []
    assert not outcome["pending"]
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


def test_boss_01_exact_group_allocation_and_minimum_budget_increase(chat):
    from app.models import DishNutrition
    from itertools import combinations

    client, factory, turn = chat
    headers = auth(client, budget=3000, diet="nonveg", allergens=[])
    rows = [
        *[("vegan-" + str(i), "vegan", False, 125, 4.9 if i < 3 else 4.6, 1 if i < 3 else 2, []) for i in range(4)],
        *[("veg-" + str(i), "veg", False, 130, 4.8, 1, []) for i in range(4)],
        ("jain", "veg", True, 125, 4.7, 1, []),
        *[("other-" + str(i), "nonveg", False, 135, 4.6, 1, ["peanut"] if i == 3 else []) for i in range(4)],
    ]
    with factory() as db:
        db.execute(update(Dish).values(available=False))
        load_catalogue(db, [
            {"id": "demo-r1", "name": "Synthetic allocation restaurant", "city": "Bengaluru",
             "is_open": True, "cuisine": ["Indian"], "rating": 4.8, "distance_km": 1, "delivery_fee": 20},
        ], [
            {"id": dish, "name": dish, "diet": diet, "jain_friendly": jain, "price": price, "rating": rating,
             "servings": servings, "course": "main", "allergens": allergens, "prep_minutes": 20,
             "spice_level": "medium", "restaurant_id": "demo-r1"}
            for dish, diet, jain, price, rating, servings, allergens in rows
        ])
    expected_groups = [4, 3, 2, 1, 2]
    feasible = turn(headers, SPEC["BOSS_01"]["input"])
    data = feasible["data"]
    assert data["status"] == "FEASIBLE"
    assert len({item["id"] for item in data["items"]}) == 12
    assert [sum(item["group"] == group for item in data["items"]) for group in range(5)] == expected_groups
    for item in data["items"]:
        if item["group"] == 0:
            assert item["diet"] in {"veg", "vegan"}
        if item["group"] == 1:
            assert item["diet"] == "vegan"
        if item["group"] == 2:
            assert item["allergens"] == []
        if item["group"] == 3:
            assert item["jain_friendly"]
        assert item["delivery_eta_minutes"] <= 25
    assert data["average_rating"] == pytest.approx((3 * 4.9 + 4 * 4.8 + 4.7 + 4 * 4.6) / 12)
    assert data["wasted_servings"] == 0

    with factory() as db:
        for dish, *_ in rows:
            db.get(Dish, dish).price_paise += 5000
        db.commit()
    shortage = turn(headers, SPEC["BOSS_01"]["input"])["data"]
    assert shortage["status"] == "BUDGET_INFEASIBLE"
    # Omitting the most expensive main still leaves every seat compatible.
    minimum = min(sum(row[3] + 50 for row in combo) + 20 for combo in combinations(rows, 12))
    assert shortage["minimum_increase_paise"] == (minimum - 1800) * 100

    with factory() as db:
        db.get(DishNutrition, "vegan-0").course = "starter"
        db.get(DishNutrition, "vegan-1").course = "starter"
        db.commit()
    impossible = turn(headers, SPEC["BOSS_01"]["input"])["data"]
    assert impossible["status"] == "STRUCTURALLY_INFEASIBLE"
    assert impossible["items"] == []
    assert client.get("/api/cart", headers=headers).json()["items"] == []
    assert client.get("/api/orders", headers=headers).json()["orders"] == []
