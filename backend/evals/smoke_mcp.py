"""Real SDK client checks for authenticated Streamable HTTP."""
import asyncio
import argparse
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
async def run(url):
    async with httpx.AsyncClient(base_url=url,trust_env=False) as rest:
        assert (await rest.post("/mcp",json={})).status_code==401
        p={"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}
        token=(await rest.post("/api/eval/token",json=p)).json()["token"]
        async with httpx.AsyncClient(headers={"Authorization":"Bearer "+token},trust_env=False) as http:
            async with streamable_http_client(url+"/mcp",http_client=http) as (read,write,_):
                async with ClientSession(read,write) as s:
                    await s.initialize()
                    tools={t.name:t for t in (await s.list_tools()).tools}
                    required={"search_restaurants","get_menu","add_to_cart","view_cart","preview_order","place_order","track_order","cancel_order"}
                    assert required <= tools.keys()
                    assert all(tools[name].outputSchema for name in required)
                    async def call(name,args={},error=False):
                        r=await s.call_tool(name,args);assert r.isError==error,(name,r)
                        return r.structuredContent
                    found=await call("search_restaurants",{"limit":1,"max_price":300})
                    d=found["restaurants"][0]["matching_dishes"][0]
                    await call("get_menu",{"restaurant_id":d["restaurant_id"]})
                    await call("place_order",{"confirmation_id":"fake"},True)
                    await call("add_to_cart",{"dish_id":"syn-1-01-03"},True)
                    await call("add_to_cart",{"dish_id":"syn-1-01-07"},True)
                    await call("add_to_cart",{"dish_id":"syn-1-10-02"},True)
                    await call("add_to_cart",{"dish_id":d["id"],"quantity":99},True)
                    await call("add_to_cart",{"dish_id":d["id"]})
                    preview=await call("preview_order")
                    await call("update_cart_item",{"dish_id":d["id"],"quantity":1})
                    await call("place_order",{"confirmation_id":preview["confirmation_id"]},True)
                    preview=await call("preview_order")
                    order=await call("place_order",{"confirmation_id":preview["confirmation_id"]})
                    await call("place_order",{"confirmation_id":preview["confirmation_id"]},True)
                    await call("track_order",{"order_id":order["id"]})
                    await call("cancel_order",{"order_id":order["id"]})
                    print(f"MCP SDK smoke passed: {len(tools)} tools, required schemas, auth, guardrails, confirmation and lifecycle")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--url",default="http://127.0.0.1:8000");asyncio.run(run(p.parse_args().url))
