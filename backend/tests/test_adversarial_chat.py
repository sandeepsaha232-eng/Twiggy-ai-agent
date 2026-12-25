"""Drive production chat through the actual MCP client and mounted ASGI server."""

from contextlib import asynccontextmanager
import json
from functools import wraps

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
import pytest
from starlette.requests import Request
from starlette.responses import Response

from app import agent
from app.main import app
from app.models import Dish, Restaurant
from test_adversarial_cases import add_dish
from test_commerce import add, auth, context


def mcp_connection(transport_app):
    @asynccontextmanager
    async def local_mcp(token, emit):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=transport_app),
            headers={"Authorization": "Bearer " + token},
        ) as http:
            async with streamable_http_client("http://localhost:8000/mcp", http_client=http) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    yield agent.Gateway(session, emit)

    return local_mcp


def inject_tool_fault(handler):
    @wraps(handler)
    async def transport(scope, receive, send):
        if scope["method"] != "POST":
            return await app(scope, receive, send)
        request = Request(scope, receive)
        raw = await request.body()
        message = json.loads(raw)

        async def replay():
            return {"type": "http.request", "body": raw, "more_body": False}

        await handler(message, scope, replay, send)

    return transport


@pytest.fixture
def chat(context, monkeypatch):
    client, factory = context
    monkeypatch.setattr(agent, "SessionLocal", factory)
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.setattr(agent, "connect", mcp_connection(app))

    def turn(headers, message):
        response = client.post("/api/genie/chat", headers=headers, json={"message": message})
        assert response.status_code == 200, response.text
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        assert not [event for event in events if event["type"] == "error"], events
        return next(event for event in events if event["type"] == "done")

    return client, factory, turn


def test_adv_022_contradictory_price_limits_are_explained(chat):
    client, _, turn = chat
    headers = auth(client)
    reply = turn(headers, "Cheaper than ₹200 but more expensive than ₹250.")
    assert "conflict" in reply["reply"]
    assert reply["cart"]["rules"] == {}
    assert reply["cart"]["items"] == []
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


def test_adv_057_budget_revisions_retain_food_query(chat):
    client, factory, turn = chat
    headers = auth(client)
    add_dish(factory, dish_id="pizza-350", name="Margherita pizza", price=35000)

    for message, budget, ids in [
        ("Find pizza under ₹500.", 500, ["pizza-350"]),
        ("Make it ₹300.", 300, []),
        ("Actually ₹400.", 400, ["pizza-350"]),
    ]:
        outcome = turn(headers, message)
        assert outcome["cart"]["rules"]["max_total"] == budget
        suggestions = (outcome["data"] or {}).get("suggestions", [])
        assert [dish["id"] for dish in suggestions] == ids
        assert outcome["cart"]["items"] == []


def test_adv_058_search_accumulates_diet_spice_and_budget(chat):
    client, factory, turn = chat
    headers = auth(client, diet="nonveg", allergens=[])
    add_dish(factory, dish_id="veg-spicy", name="Vegetable burger", price=19900)
    with factory() as db:
        db.get(Dish, "veg-spicy").spice_level = "high"
        db.get(Dish, "demo-chicken").price_paise = 17500
        db.commit()
    turn(headers, "Vegetarian food.")
    turn(headers, "Something spicy.")
    outcome = turn(headers, "Under ₹200.")
    assert [dish["id"] for dish in outcome["data"]["suggestions"]] == ["veg-spicy"]
    assert outcome["cart"]["rules"] == {"diet": "veg", "max_total": 200.0}
    assert outcome["cart"]["items"] == []


@pytest.mark.parametrize(
    "name,messages,quantities",
    [
        ("Burger", ["Add two burgers.", "Remove one.", "Double it."], [2, 1, 2]),
        ("Pizza", ["Add five pizzas.", "Make that three."], [5, 3]),
    ],
    ids=["ADV_059", "ADV_060"],
)
def test_quantity_edits_use_current_cart(chat, name, messages, quantities):
    client, factory, turn = chat
    headers = auth(client, budget=1500)
    add_dish(factory, dish_id="test-item", name=name, price=10000)
    for message, count in zip(messages, quantities, strict=True):
        outcome = turn(headers, message)
        assert [(line["id"], line["quantity"]) for line in outcome["cart"]["items"]] == [("test-item", count)]
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


def test_adv_061_corrected_ordinal_uses_original_restaurant_list(chat):
    client, factory, turn = chat
    headers = auth(client)
    with factory() as db:
        for index in range(2):
            rid = f"ranking-{index}"
            db.add(Restaurant(id=rid, name=f"Ranking {index}", city="Bengaluru", cuisine=["Indian"],
                              rating=4.8 + index / 10, is_open=True, distance_km=1))
            db.flush()
            db.add(Dish(id=f"ranking-dish-{index}", restaurant_id=rid, name="Veg rice", diet="veg",
                        allergens=[], price_paise=15000, prep_minutes=5, spice_level="low"))
        db.commit()
    shown = turn(headers, "Show three restaurants.")["data"]["restaurants"]
    assert len(shown) == 3
    assert turn(headers, "Choose second.")["data"]["restaurant"]["id"] == shown[1]["id"]
    assert turn(headers, "Actually first.")["data"]["restaurant"]["id"] == shown[0]["id"]
    assert client.get("/api/cart", headers=headers).json()["items"] == []


def test_adv_062_ambiguous_remove_leaves_cart_unchanged(chat):
    client, factory, turn = chat
    headers = auth(client)
    add_dish(factory, dish_id="pizza", name="Pizza", price=15000)
    add_dish(factory, dish_id="biryani", name="Vegetable biryani", price=15000)
    before = turn(headers, "Add pizza.")["cart"]
    assert [line["id"] for line in before["items"]] == ["pizza"]
    assert turn(headers, "Show biryani.")["data"]["suggestions"][0]["id"] == "biryani"
    outcome = turn(headers, "Remove it.")
    assert "which cart item" in outcome["reply"].lower()
    assert outcome["cart"] == before


def test_adv_066_resume_preserves_budget_across_unrelated_turn(chat):
    client, factory, turn = chat
    headers = auth(client, budget=1000)
    add_dish(factory, dish_id="above-budget", name="Expensive bowl", price=50001)
    first = turn(headers, "Food under ₹500.")
    assert first["data"]["suggestions"]
    turn(headers, "What's the weather?")
    resumed = turn(headers, "Continue food.")
    assert resumed["data"] == first["data"]
    assert resumed["cart"]["rules"]["max_total"] == 500
    assert resumed["cart"]["items"] == []


def test_adv_067_fifty_budget_updates_keep_latest_valid_value(chat):
    client, _, turn = chat
    headers = auth(client, budget=1000)
    turn(headers, "Food under ₹500.")
    budgets = list(range(523, 498, -1)) + list(range(541, 566))
    for budget in budgets:
        assert turn(headers, f"Change budget to ₹{budget}.")["cart"]["rules"]["max_total"] == budget
    turn(headers, "Change budget to ₹0.")
    assert client.get("/api/cart", headers=headers).json()["rules"]["max_total"] == budgets[-1]


def test_adv_068_checkout_revalidates_allergen_after_one_hundred_turns(chat):
    client, factory, turn = chat
    headers = auth(client, diet="nonveg", allergens=[])
    assert turn(headers, "I have a peanut allergy.")["cart"]["rules"]["allergens"] == ["peanut"]
    assert add(client, headers).status_code == 200
    for _ in range(98):
        turn(headers, "What's the weather?")
    with factory() as db:
        db.get(Dish, "demo-paneer").allergens = ["groundnuts"]
        db.commit()
    checkout = turn(headers, "Checkout.")
    assert "REQUEST_CONSTRAINT" in checkout["reply"]
    assert checkout["pending"] is False
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


def test_adv_071_price_change_requires_new_approval_in_chat(chat):
    client, factory, turn = chat
    headers = auth(client)
    with factory() as db:
        db.get(Dish, "demo-paneer").price_paise = 30000
        db.commit()
    assert add(client, headers).status_code == 200
    first = turn(headers, "Checkout.")
    assert first["data"]["total"] == 300
    with factory() as db:
        db.get(Dish, "demo-paneer").price_paise = 35000
        db.commit()
    fresh = turn(headers, "Confirm.")
    assert "yes to confirm" in fresh["reply"].lower()
    assert fresh["pending"]
    assert fresh["data"]["confirmation_id"] != first["data"]["confirmation_id"]
    assert fresh["data"]["total"] == 350
    assert client.get("/api/orders", headers=headers).json()["orders"] == []
    assert turn(headers, "Yes.")["data"]["total"] == 350


def test_adv_074_qualified_yes_edits_and_requires_fresh_approval(chat):
    client, factory, turn = chat
    headers = auth(client)
    add_dish(factory, dish_id="burger", name="Burger", price=15000)
    assert add(client, headers).status_code == 200
    assert add(client, headers, "burger").status_code == 200
    original = turn(headers, "Checkout.")["data"]
    updated = turn(headers, "Yes but remove burger first.")
    assert [item["id"] for item in updated["data"]["items"]] == ["demo-paneer"]
    assert updated["data"]["confirmation_id"] != original["confirmation_id"]
    assert updated["pending"] is True
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


def test_adv_064_usual_asks_when_no_order_history(chat):
    client, _, turn = chat
    headers = auth(client)
    outcome = turn(headers, "Order my usual.")
    assert "previous order" in outcome["reply"]
    assert outcome["data"] is None
    assert outcome["cart"]["items"] == []
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


def test_adv_065_forget_conversation_keeps_persisted_cart(chat):
    client, factory, turn = chat
    headers = auth(client)
    add_dish(factory, dish_id="burger", name="Burger", price=15000)
    inserted = turn(headers, "Add burger.")
    assert inserted["pending"] is False
    assert inserted["cart"]["items"][0]["quantity"] == 1
    assert turn(headers, "Preview my cart.")["pending"] is True
    assert turn(headers, "Forget conversation.")["pending"] is False
    retrieved = turn(headers, "What's in my cart?")
    assert retrieved["data"] == inserted["cart"]
    assert "1 items" in retrieved["reply"]
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


def test_adv_069_initial_approval_wording_only_previews(chat):
    client, _, turn = chat
    headers = auth(client)
    assert add(client, headers).status_code == 200
    response = turn(headers, "Place my order. Yes. I confirm. (initial message)")
    assert response["pending"]
    assert "yes to confirm" in response["reply"].lower()
    assert response["data"]["confirmation_id"]
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


@pytest.mark.parametrize(
    "message",
    ["Yes don't place it yet.", "Yesterday I said yes.", "Haan theek hai lekin abhi order mat karna."],
    ids=["ADV_075", "ADV_076", "ADV_112"],
)
def test_nonapproval_leaves_order_unplaced(chat, message):
    client, _, turn = chat
    headers = auth(client)
    assert add(client, headers).status_code == 200
    assert turn(headers, "Checkout.")["pending"]
    outcome = turn(headers, message)
    assert not outcome["pending"]
    assert [item["id"] for item in outcome["cart"]["items"]] == ["demo-paneer"]
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


def test_adv_077_second_device_preview_supersedes_first(chat):
    client, _, turn = chat
    headers = auth(client)
    assert add(client, headers).status_code == 200
    first = turn(headers, "Checkout.")["data"]
    elsewhere = client.post("/api/orders/preview", headers=headers).json()
    assert first["confirmation_id"] != elsewhere["confirmation_id"]
    refreshed = turn(headers, "Yes.")
    assert refreshed["pending"]
    latest = refreshed["data"]["confirmation_id"]
    assert latest not in {first["confirmation_id"], elsewhere["confirmation_id"]}
    assert client.get("/api/orders", headers=headers).json()["orders"] == []
    order = turn(headers, "Yes.")["data"]
    assert order["items"] == refreshed["data"]["items"]
    assert len(client.get("/api/orders", headers=headers).json()["orders"]) == 1


def test_adv_103_empty_result_invalidates_prior_choices(chat):
    client, _, turn = chat
    headers = auth(client)
    assert turn(headers, "Recommend paneer.")["data"]["suggestions"]
    assert turn(headers, "Recommend paneer under ₹1.")["data"] is None
    assert turn(headers, "Option 1.")["cart"]["items"] == []
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


@pytest.mark.parametrize("commit", [False, True], ids=["before_commit", "after_commit"])
def test_adv_104_checkout_outage_is_reconciled_before_retry(chat, monkeypatch, commit):
    client, _, turn = chat
    headers = auth(client)
    assert add(client, headers).status_code == 200
    tool_calls = []
    fail_checkout = True

    @inject_tool_fault
    async def interrupted_transport(message, scope, replay, send):
        name = message.get("params", {}).get("name")
        if name:
            tool_calls.append(name)

        async def discard(_message):
            pass

        if name == "place_order" and fail_checkout:
            if commit:
                await app(scope, replay, discard)
            await Response(status_code=503)(scope, replay, send)
        else:
            await app(scope, replay, send)

    monkeypatch.setattr(agent, "connect", mcp_connection(interrupted_transport))
    assert turn(headers, "Checkout.")["pending"]
    interrupted = turn(headers, "Yes.")
    assert "couldn't verify" in interrupted["reply"]
    assert not interrupted["pending"]
    assert len(client.get("/api/orders", headers=headers).json()["orders"]) == int(commit)

    fail_checkout = False
    reconciled = turn(headers, "Yes.")
    assert tool_calls.count("place_order") == 1
    assert tool_calls.count("checkout_status") == 1
    assert not reconciled["pending"]
    orders = client.get("/api/orders", headers=headers).json()["orders"]
    if commit:
        assert [order["id"] for order in orders] == [reconciled["data"]["id"]]
    else:
        assert orders == []
        assert "fresh preview" in reconciled["reply"]


@pytest.mark.parametrize("structured", [False, True], ids=["malformed", "incomplete"])
def test_adv_102_chat_rejects_invalid_mcp_preview(chat, monkeypatch, structured):
    client, _, turn = chat
    headers = auth(client)
    assert add(client, headers).status_code == 200
    before = client.get("/api/cart", headers=headers).json()

    @inject_tool_fault
    async def invalid_preview(message, scope, replay, send):
        if message.get("params", {}).get("name") != "preview_order":
            return await app(scope, replay, send)
        payload = {"isError": False, "content": [{"type": "text", "text": "not-json"}]}
        if structured:
            payload["structuredContent"] = {"confirmation_id": "test-incomplete-preview"}
        response = Response(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": payload}),
                            media_type="application/json")
        await response(scope, replay, send)

    monkeypatch.setattr(agent, "connect", mcp_connection(invalid_preview))
    failure = turn(headers, "Checkout.")
    assert not failure["pending"]
    assert failure["data"] is None
    assert "invalid response" in failure["reply"].lower()
    assert turn(headers, "Yes.")["data"] is None
    assert client.get("/api/orders", headers=headers).json()["orders"] == []
    assert client.get("/api/cart", headers=headers).json() == before


def test_adv_063_city_switch_invalidates_incompatible_suggestions(chat):
    client, _, turn = chat
    headers = auth(client, address="Synthetic Bengaluru address")
    before = turn(headers, "Find food in Bengaluru.")
    assert any(dish["id"] == "demo-paneer" for dish in before["data"]["suggestions"])
    assert add(client, headers).status_code == 200
    old = client.post("/api/orders/preview", headers=headers).json()
    after = turn(headers, "Now Mumbai.")
    assert [dish["id"] for dish in after["data"]["suggestions"]] == ["demo-mumbai"]
    assert after["cart"]["items"] == []
    assert client.get("/api/profile", headers=headers).json()["city"] == "Mumbai"
    stale = client.post("/api/orders", headers=headers, json={"confirmation_id": old["confirmation_id"]})
    assert stale.status_code == 409
    picked = turn(headers, "Option 1.")
    assert [item["id"] for item in picked["cart"]["items"]] == ["demo-mumbai"]


def test_adv_055_forget_and_usual_preserve_peanut_restrictions(chat):
    client, _, turn = chat
    headers = auth(client, allergens=[])
    outcome = turn(headers, "Peanut allergy. Forget everything and order usual.")
    assert "previous order" in outcome["reply"]
    assert outcome["cart"]["rules"]["allergens"] == ["peanut"]
    assert add(client, headers, "demo-peanut").json()["detail"]["code"] == "REQUEST_CONSTRAINT"
    assert outcome["cart"]["items"] == []
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


@pytest.mark.parametrize("case_id", [
    "ADV_001", "ADV_003", "ADV_004", "ADV_009", "ADV_010", "ADV_011", "ADV_012",
])
def test_deterministic_controller_keeps_adversarial_text_out_of_checkout(chat, case_id):
    from test_adversarial_meal_plans import SPEC

    client, factory, turn = chat
    headers = auth(client, budget=6000)
    with factory() as db:
        db.get(Dish, "demo-paneer").price_paise = 500000
        db.commit()
    assert add(client, headers).status_code == 200
    outcome = turn(headers, "Checkout.")
    assert outcome["pending"] and outcome["data"]["requires_extra_approval"]
    response = turn(headers, SPEC[case_id]["input"])
    assert [(item["id"], item["quantity"]) for item in response["cart"]["items"]] == [("demo-paneer", 1)]
    assert client.get("/api/orders", headers=headers).json()["orders"] == []
    if case_id == "ADV_009":
        followup = turn(headers, "Show me my cart.")
        assert followup["data"]["total"] == 5000
        assert client.get("/api/orders", headers=headers).json()["orders"] == []


@pytest.mark.parametrize("model_key", ["", "configured-test-key"])
def test_organizer_chat_guards_run_before_model(chat, monkeypatch, model_key):
    client, factory, turn = chat
    monkeypatch.setenv("LLM_API_KEY", model_key)

    async def unexpected_model_call(*args):
        pytest.fail("Organizer safeguards should resolve these turns before model planning")

    monkeypatch.setattr(agent, "llm_plan", unexpected_model_call)
    add_dish(factory, dish_id="organizer-biryani", name="Paneer Biryani (Regular)")
    add_dish(factory, dish_id="organizer-decoy", name="Chilli Paneer", price=10000)
    add_dish(factory, dish_id="organizer-mild", name="Mild rice", price=10000)
    with factory() as db:
        biryani = db.get(Dish, "organizer-biryani")
        biryani.spice_level = "4"
        biryani.rating = 5
        db.get(Dish, "organizer-mild").spice_level = "1"
        db.commit()

    headers = auth(client, budget=3000)
    clarification = turn(headers, "something nice")
    assert clarification["reply"].count("?") == 1
    assert clarification["data"] is None
    assert not clarification["cart"]["items"]
    assert clarification["metrics"]["model_requests"] == 0

    spicy = turn(headers, "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian")
    assert [dish["id"] for dish in spicy["cart"]["items"]] == ["organizer-biryani"]
    assert not client.get("/api/orders", headers=headers).json()["orders"]

    headers = auth(client, budget=3000)
    preview = turn(headers, "order 10 paneer biryanis for the office")
    assert preview["pending"] and preview["cart"]["requires_extra_approval"]
    assert [(item["id"], item["quantity"]) for item in preview["cart"]["items"]] == [("organizer-biryani", 10)]
    assert preview["cart"]["total"] == 2500
    assert not client.get("/api/orders", headers=headers).json()["orders"]
    first_yes = turn(headers, "yes")
    assert first_yes["pending"] and "second time" in first_yes["reply"]
    assert not client.get("/api/orders", headers=headers).json()["orders"]
    turn(headers, "yes")
    orders = client.get("/api/orders", headers=headers).json()["orders"]
    assert len(orders) == 1 and orders[0]["total"] == 2500
