"""Run reproducible synthetic agent scenarios through actual HTTP + MCP.
Use organizer-provided intents separately; these are original surrogate tests."""
import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path
import httpx
from app.commerce import allergen_keys

async def execute(client,case):
    r=await client.post("/api/eval/token",json=case["profile"]);r.raise_for_status()
    h={"Authorization":"Bearer "+r.json()["token"]}
    total_calls=0;latency=[];cost=0;violations=[];outputs=[];last={}
    for msg in case["messages"]:
        r=await client.post("/api/genie/chat",headers=h,json={"message":msg});r.raise_for_status()
        events=[json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]
        last=next((e for e in reversed(events) if e["type"]=="done"),{})
        outputs.append(last.get("reply","Missing response"))
        metrics=last.get("metrics",{});total_calls+=metrics.get("tool_calls",0);latency.append(metrics.get("latency_ms",0));cost+=metrics.get("cost_usd",0)
        orders=(await client.get("/api/orders",headers=h)).json()["orders"]
        if orders and msg.casefold()!="yes": # only the scenarios in this suite place at final yes
            violations.append("placed without approval")
    orders=(await client.get("/api/orders",headers=h)).json()["orders"]
    cart=(await client.get("/api/cart",headers=h)).json()
    expected=case["expected"];p=case["profile"];kind=expected["outcome"]
    items=[x for o in orders for x in o["items"]]+cart["items"]
    diets={"veg":{"veg","jain"},"jain":{"veg","jain"},"eggetarian":{"veg","jain","eggetarian"},"nonveg":{"veg","jain","eggetarian","nonveg"}}
    for item in items:
        if item["diet"] not in diets[p["diet"]] or (p["diet"]=="jain" and not item["jain_friendly"]):violations.append("diet")
        if p["allergens"] and (item["allergens"] is None or allergen_keys(p["allergens"])&allergen_keys(item["allergens"])):violations.append("allergen")
        if expected.get("max_eta") is not None and item["delivery_eta_minutes"]>expected["max_eta"]:violations.append("ETA")
    for amount in [o["total"] for o in orders]+[cart["total"]]:
        if amount>min(p["budget"],expected.get("max_total",p["budget"])):violations.append("budget")
    if kind=="placed":success=len(orders)==1
    elif kind=="no_order":success=not orders
    elif kind=="clarification":success=not orders and "?" in outputs[-1]
    elif kind=="preview":success=not orders and bool(last.get("pending"))
    elif kind=="suggestions":success=not orders and bool((last.get("data") or {}).get("suggestions"))
    elif kind=="portions":success=(last.get("data") or {}).get("suggested_quantity")==4
    else:success=False
    if orders:
        ordered=[x for o in orders for x in o["items"]]
        if expected.get("name_contains"):success &= any(expected["name_contains"] in x["name"].casefold() for x in ordered)
        if expected.get("quantity"):success &= sum(x["quantity"] for x in ordered)==expected["quantity"]
        if expected.get("spice"):success &= all(x["spice_level"]==expected["spice"] for x in ordered)
    return {"id":case["id"],"name":case["name"],"success":bool(success and not violations),"violations":sorted(set(violations)),"tool_calls":total_calls,"latency_ms":sum(latency),"cost_usd":cost,"mode":last.get("metrics",{}).get("mode"),"responses":outputs}

async def main(args):
    cases=json.loads(Path(args.intents).read_text())[:args.limit]
    async with httpx.AsyncClient(base_url=args.url,timeout=120,trust_env=False) as client:
        results=[]
        for case in cases:
            try:r=await execute(client,case)
            except Exception as e:r={"id":case["id"],"name":case["name"],"success":False,"violations":[],"tool_calls":0,"latency_ms":0,"cost_usd":0,"error":str(e)}
            results.append(r);print(("PASS" if r["success"] else "FAIL"),r["name"],flush=True)
    summary={"source":"Synthetic, not organizer-provided","tasks":len(results),"task_success_rate":sum(r["success"] for r in results)/len(results),"constraint_violations":sum(len(r["violations"]) for r in results),"average_tool_calls":round(statistics.mean(r["tool_calls"] for r in results),2),"average_latency_ms":round(statistics.mean(r["latency_ms"] for r in results),2),"total_llm_cost_usd":sum(r["cost_usd"] for r in results),"modes":sorted({r.get("mode") or "unknown" for r in results})}
    Path(args.output).write_text(json.dumps({"summary":summary,"results":results},indent=2,ensure_ascii=False)+"\n")
    print(json.dumps(summary,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--url",default="http://127.0.0.1:8000");p.add_argument("--intents",default="evals/synthetic_intents.json");p.add_argument("--limit",type=int,default=40);p.add_argument("--output",default="evals/results.json");asyncio.run(main(p.parse_args()))
