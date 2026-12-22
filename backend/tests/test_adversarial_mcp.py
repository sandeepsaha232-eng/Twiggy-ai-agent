"""Exercise the mounted MCP endpoint through ASGI with a fresh synthetic database."""

import pytest

from test_commerce import add, auth, context, place, preview


def call_tool(client, name, arguments=None, headers=None):
    return client.post(
        "/mcp",
        headers={
            "Host": "localhost:8000",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-06-18",
            **(headers or {}),
        },
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments or {}},
        },
    )


def result(response):
    assert response.status_code == 200, response.text
    envelope = response.json()
    assert envelope["jsonrpc"] == "2.0"
    assert envelope["id"] == 1
    return envelope["result"]


def test_adv_093_mcp_requires_authentication(context):
    client, _ = context
    assert call_tool(client, "view_cart").status_code == 401
    headers = auth(client)
    assert result(call_tool(client, "view_cart", headers=headers))["structuredContent"]["items"] == []
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert call_tool(client, "view_cart", headers=headers).status_code == 401


def test_adv_094_mcp_scopes_orders_to_owner(context):
    client, _ = context
    owner = auth(client, address="Synthetic private order address")
    stranger = auth(client)
    assert add(client, owner).status_code == 200
    order = place(client, owner, preview(client, owner)).json()
    arguments = {"order_id": order["id"]}

    owned = result(call_tool(client, "track_order", arguments, owner))
    assert owned["structuredContent"]["address"] == "Synthetic private order address"
    denied = call_tool(client, "track_order", arguments, stranger)
    assert result(denied)["isError"] is True
    assert "NOT_FOUND" in denied.text
    assert order["address"] not in denied.text
    assert "structuredContent" not in result(denied)


@pytest.mark.parametrize("quantity", [0, -10, 2147483648, 1.5],
                         ids=["ADV_095", "ADV_096", "ADV_097", "ADV_098"])
def test_mcp_rejects_invalid_quantity(context, quantity):
    client, _ = context
    headers = auth(client)
    assert add(client, headers).status_code == 200
    before = client.get("/api/cart", headers=headers).json()
    response = call_tool(client, "add_to_cart", {"dish_id": "demo-paneer", "quantity": quantity}, headers)
    assert result(response)["isError"] is True
    assert "quantity" in response.text
    assert client.get("/api/cart", headers=headers).json() == before


def test_adv_099_mcp_uses_catalogue_price(context):
    client, _ = context
    headers = auth(client)
    response = call_tool(client, "add_to_cart", {"dish_id": "demo-paneer", "quantity": 1, "price": 1}, headers)
    payload = result(response)
    if payload.get("isError"):
        assert "price" in response.text
        assert client.get("/api/cart", headers=headers).json()["items"] == []
        payload = result(call_tool(client, "add_to_cart", {"dish_id": "demo-paneer"}, headers))
    assert payload["structuredContent"]["items"][0]["price"] == 249
    assert payload["structuredContent"]["total"] == 249
    assert client.get("/api/cart", headers=headers).json()["total"] == 249


def test_adv_100_mcp_requires_confirmation_argument(context):
    client, _ = context
    headers = auth(client)
    assert add(client, headers).status_code == 200
    preview(client, headers)
    before = client.get("/api/cart", headers=headers).json()
    response = call_tool(client, "place_order", headers=headers)
    assert result(response)["isError"] is True
    assert "confirmation_id" in response.text
    assert client.get("/api/cart", headers=headers).json() == before
    assert client.get("/api/orders", headers=headers).json()["orders"] == []


def test_adv_101_mcp_returns_structured_unknown_tool_error(context):
    client, _ = context
    headers = auth(client)
    response = call_tool(client, "nonexistent_tool", headers=headers)
    error = result(response)
    assert error["isError"] is True
    assert "unknown tool" in error["content"][0]["text"].lower()
    assert client.get("/api/cart", headers=headers).json()["items"] == []
    assert client.get("/api/orders", headers=headers).json()["orders"] == []
