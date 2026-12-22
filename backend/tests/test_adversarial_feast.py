"""Group allocation and stale approval checks with actual independent member profiles."""

from app.models import Dish
from app.seed import load_catalogue
from sqlalchemy import update

from test_commerce import auth, context, place, preview


def group(client, people, budget):
    owner = people[0]
    created = client.post("/api/feast", headers=owner, json={"title": "Synthetic dinner", "budget": budget})
    assert created.status_code == 201
    fid = created.json()["id"]
    for person in people[1:]:
        assert client.post(f"/api/feast/{fid}/join", headers=person).status_code == 200
    return fid


def choose(client, fid, headers, dish):
    response = client.put(f"/api/feast/{fid}/selection", headers=headers, json={"dish_id": dish})
    assert response.status_code == 200, response.text


def test_adv_115_ten_member_feast_solves_conflicting_diet_allocations(context):
    client, factory = context
    diets = ["nonveg", "veg", "veg", "vegan", "vegan", "jain", "jain", "eggetarian", "nonveg", "nonveg"]
    people = [auth(client, diet=diet, budget=2000, allergens=["peanut"] if index % 2 else ["soy"])
              for index, diet in enumerate(diets)]
    profiles = {client.get("/api/profile", headers=headers).json()["id"]: (index, diet)
                for index, (headers, diet) in enumerate(zip(people, diets, strict=True))}
    rows = [
        ("jain", "veg", True, ["soy"], 125),
        ("vegan", "vegan", False, ["peanut"], 140),
        ("jain-safe", "veg", True, [], 155),
        ("vegan-safe", "vegan", False, [], 165),
        ("veg", "veg", False, [], 115),
        ("egg", "eggetarian", False, [], 100),
        ("chicken", "nonveg", False, [], 80),
    ]
    with factory() as db:
        db.execute(update(Dish).values(available=False))
        load_catalogue(db, [], [
            {"id": key, "name": key, "restaurant_id": "demo-r1", "diet": diet, "allergens": allergens,
             "jain_friendly": jain, "price": price, "spice_level": "low", "prep_minutes": 9}
            for key, diet, jain, allergens, price in rows
        ])
    fid = group(client, people, 1500)
    output = client.get(f"/api/feast/{fid}/optimize", headers=people[0]).json()
    allocation = output["allocation"]
    assert allocation["status"] == "FEASIBLE"
    assert allocation["total_paise"] <= 150000
    assert len(allocation["items"]) == len(profiles) == 10
    assert {item["member_id"] for item in allocation["items"]} == set(profiles)
    assert output["shared_options"] == []
    for item in allocation["items"]:
        index, diet = profiles[item["member_id"]]
        _, classified, jain, allergens, _ = next(row for row in rows if row[0] == item["dish_id"])
        assert ("peanut" if index % 2 else "soy") not in allergens
        if diet == "vegan":
            assert classified == "vegan"
        elif diet == "jain":
            assert jain
        elif diet == "veg":
            assert classified in {"veg", "vegan"}

    no_budget = group(client, people, 900)
    refused = client.get(f"/api/feast/{no_budget}/optimize", headers=people[0]).json()
    assert refused["allocation"]["status"] == "NO_ALLOCATION_WITHIN_BUDGET"
    assert client.get("/api/cart", headers=people[0]).json()["items"] == []
    assert client.get("/api/orders", headers=people[0]).json()["orders"] == []


def test_adv_116_member_change_after_preview_invalidates_approval_and_recalculates(context):
    client, _ = context
    host = auth(client, budget=1000)
    guest = auth(client)
    fid = group(client, [host, guest], 800)
    choose(client, fid, host, "demo-paneer")
    choose(client, fid, guest, "demo-paneer")
    assert client.post(f"/api/feast/{fid}/prepare-cart", headers=host).status_code == 200
    old = preview(client, host)

    profile = client.put("/api/profile", headers=guest, json={
        "allergens": ["milk"], "diet": "veg", "city": "Bengaluru", "budget": 500,
    })
    assert profile.status_code == 200
    stale = place(client, host, old)
    assert stale.status_code == 409
    assert stale.json()["detail"]["code"] == "GROUP_CHANGED"
    assert client.get("/api/orders", headers=host).json()["orders"] == []

    choices = client.get(f"/api/feast/{fid}/optimize", headers=host).json()
    for_guest = next(item for item in choices["allocation"]["items"] if item["member_id"] == profile.json()["id"])
    assert for_guest["dish_id"] == "demo-jain"
    assert client.delete("/api/cart", headers=host).status_code == 200
    choose(client, fid, guest, for_guest["dish_id"])
    prepared = client.post(f"/api/feast/{fid}/prepare-cart", headers=host)
    assert prepared.status_code == 200, prepared.text
    fresh = preview(client, host)
    assert fresh != old
    assert place(client, host, old).status_code == 409
    placed = place(client, host, fresh)
    assert placed.status_code == 201
    assert {item["id"]: item["quantity"] for item in placed.json()["items"]} == {"demo-paneer": 1, "demo-jain": 1}
