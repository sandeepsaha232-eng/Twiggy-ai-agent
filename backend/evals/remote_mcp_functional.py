"""Functional MCP checks for an authorized, isolated synthetic demo deployment.

No order placement, payments, scheduling or security testing is performed.
Run from backend with --url BASE_URL --synthetic-demo.
"""
import argparse
import asyncio
import json

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def discover(session):
    tools = {}
    cursor = None
    while True:
        page = await session.list_tools(cursor=cursor)
        tools.update((tool.name, tool) for tool in page.tools)
        cursor = page.nextCursor
        if not cursor:
            return tools


async def run(base):
    results = {}
    async with httpx.AsyncClient(base_url=base, timeout=40) as rest:
        async def fresh_user():
            response = await rest.post("/api/eval/token", json={
                "diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 2000,
            })
            response.raise_for_status()
            return response.json()["token"]

        # Discovery uses a fresh evaluation account, as do the functional scenarios.
        token = await fresh_user()
        async with httpx.AsyncClient(headers={"Authorization": "Bearer " + token}, timeout=40) as http:
            async with streamable_http_client(base + "/mcp", http_client=http) as (reader, writer, _):
                async with ClientSession(reader, writer) as session:
                    await session.initialize()
                    tools = await discover(session)
                    for name in tools:
                        results[name] = ("BLOCKED", "No isolated synthetic workflow supplied", "Skipped")

        async def scenario():
            token = await fresh_user()
            http = httpx.AsyncClient(headers={"Authorization": "Bearer " + token}, timeout=40)
            transport = streamable_http_client(base + "/mcp", http_client=http)
            streams = await transport.__aenter__()
            session = ClientSession(streams[0], streams[1])
            await session.__aenter__()
            await session.initialize()
            return http, transport, session

        http, transport, session = await scenario()
        async def call(name, args, expected, check):
            if name not in tools:
                return None
            try:
                response = await session.call_tool(name, args)
                if response.isError:
                    results[name] = ("FAIL", expected, "Tool returned an error")
                    return None
                data = response.structuredContent
                if data is None:
                    data = json.loads(response.content[0].text)
                ok = bool(check(data))
                if not ok or results[name][0] != "FAIL":
                    results[name] = ("PASS" if ok else "FAIL", expected,
                                     "Matched" if ok else "Result did not match")
                return data if ok else None
            except Exception:
                results[name] = ("FAIL", expected, "Unexpected response")
                return None

        try:
            found = await call("search_restaurants", {"limit": 10, "max_price": 300},
                               "Open restaurants with matching dishes",
                               lambda d: any(r.get("is_open") and r.get("matching_dishes")
                                             for r in d.get("restaurants", [])))
            dishes = [d for r in (found or {}).get("restaurants", [])
                      for d in r.get("matching_dishes", [])
                      if d.get("available") and d.get("diet") in ("veg", "jain", "vegan")]
            dish = dishes[0] if dishes else None
            await call("get_preferences", {}, "Vegetarian profile and budget 2000",
                       lambda d: d.get("diet") == "veg" and d.get("budget") == 2000)
            await call("smart_portions", {"people": 3}, "Estimate for three people",
                       lambda d: d.get("people") == 3)
            await call("mixed_portions", {"adults": 2, "children": 1, "light_eaters": 0,
                                          "serving_sizes": [1, 2]},
                       "Estimate for three people with serving options",
                       lambda d: d.get("people") == 3 and bool(d.get("options")))
            await call("quote_meals", {"max_total": 500, "diet": "veg"},
                       "Quotes within the requested total",
                       lambda d: bool(d.get("suggestions")) and
                       all(x["total_paise"] <= 50000 for x in d["suggestions"]))
            await call("rank_meals", {"request": {"objective": "fastest_shortlist"}},
                       "Ranked eligible dish IDs",
                       lambda d: bool(d.get("suggestions")) and
                       all(x.get("id") for x in d["suggestions"]))
            await call("value_engine", {}, "Current basket and offers",
                       lambda d: "current_total" in d and isinstance(d.get("offers"), list))
            if dish:
                await call("get_menu", {"restaurant_id": dish["restaurant_id"]},
                           "Menu contains the selected dish",
                           lambda d: any(x["id"] == dish["id"] for x in d.get("dishes", [])))
                added = await call("add_to_cart", {"dish_id": dish["id"], "quantity": 1},
                                   "Selected dish in cart",
                                   lambda d: any(x["id"] == dish["id"] and x["quantity"] == 1 for x in d["items"]))
                if added:
                    await call("view_cart", {}, "Added dish persists",
                               lambda d: any(x["id"] == dish["id"] and x["quantity"] == 1 for x in d["items"]))
                    await call("update_cart_item", {"dish_id": dish["id"], "quantity": 2,
                                                   "expected_version": added["version"]},
                               "Quantity becomes two",
                               lambda d: any(x["id"] == dish["id"] and x["quantity"] == 2 for x in d["items"]))
                    await call("view_cart", {}, "Updated quantity persists",
                               lambda d: any(x["id"] == dish["id"] and x["quantity"] == 2 for x in d["items"]))
                    await call("preview_order", {}, "Preview matches cart",
                               lambda d: bool(d.get("confirmation_id")) and
                               any(x["id"] == dish["id"] and x["quantity"] == 2 for x in d["items"]))
                    await call("clear_cart", {}, "Cart cleared",
                               lambda d: d.get("items") == [])
                    await call("view_cart", {}, "Empty cart persists", lambda d: d.get("items") == [])
            else:
                for name in ("get_menu", "add_to_cart", "update_cart_item", "preview_order", "clear_cart"):
                    if name in tools:
                        results[name] = ("BLOCKED", "Available synthetic dish", "No matching fixture")
        finally:
            await session.__aexit__(None, None, None)
            await transport.__aexit__(None, None, None)
            await http.aclose()

    for name, (status, expected, actual) in sorted(results.items()):
        print(f"{status:7} {name}: expected {expected}; actual {actual}")
    counts = {status: sum(r[0] == status for r in results.values())
              for status in ("PASS", "FAIL", "BLOCKED")}
    print(f"Coverage: {counts['PASS'] + counts['FAIL']}/{len(results)} exercised; {counts}")
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="Authorized synthetic demo backend base URL")
    parser.add_argument("--synthetic-demo", action="store_true", required=True,
                        help="Confirm this target is an isolated synthetic demo")
    args = parser.parse_args()
    try:
        raise SystemExit(asyncio.run(run(args.url.rstrip("/"))))
    except (httpx.HTTPError, OSError):
        print("BLOCKED: Could not establish the synthetic evaluation session.")
        raise SystemExit(2)
