from pathlib import Path
from contextlib import asynccontextmanager
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from app.db import Base, make_engine, get_db, request_session
from app.main import app
from app import mcp_server
from app.seed import load_catalogue, read_rows
from app.models import Confirmation, Dish, Order, Restaurant, now

@pytest.fixture
def context(tmp_path, monkeypatch):
    engine=make_engine(f"sqlite:///{tmp_path/'test.db'}")
    factory=sessionmaker(bind=engine,expire_on_commit=False)
    Base.metadata.create_all(engine)
    root=Path(__file__).resolve().parent/"fixtures"
    with factory() as db:
        load_catalogue(db,read_rows(root/"commerce_test_restaurants.json"),read_rows(root/"commerce_test_dishes.json"))
    async def override():
        async with request_session(factory) as db:
            yield db
    app.dependency_overrides[get_db]=override
    monkeypatch.setattr(mcp_server, "SessionLocal", factory)
    monkeypatch.setattr(mcp_server.mcp.session_manager, "_has_started", False)
    original=app.router.lifespan_context
    @asynccontextmanager
    async def isolated_lifespan(app):
        async with mcp_server.mcp.session_manager.run():
            yield
    app.router.lifespan_context=isolated_lifespan
    try:
        with TestClient(app) as client:
            yield client,factory
    finally:
        app.router.lifespan_context=original
    app.dependency_overrides.clear()
    engine.dispose()

def auth(client, **overrides):
    profile={"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}
    response=client.post("/api/eval/token",json=profile|overrides)
    assert response.status_code==200,response.text
    return {"Authorization":"Bearer "+response.json()["token"]}

def add(client,h,dish="demo-paneer",quantity=1):
    return client.post("/api/cart/items",headers=h,json={"dish_id":dish,"quantity":quantity})

def preview(client,h):
    r=client.post("/api/orders/preview",headers=h)
    assert r.status_code==200,r.text
    return r.json()["confirmation_id"]

def place(client,h,cid):
    return client.post("/api/orders",headers=h,json={"confirmation_id":cid})

def test_auth_and_isolation(context):
    client,_=context
    assert client.get("/api/cart").status_code==401
    signup={"name":"User","email":"user@example.com","password":"long-password","diet":"veg","city":"Bengaluru"}
    assert client.post("/api/auth/signup",json=signup).status_code==201
    assert client.post("/api/auth/signup",json=signup).status_code==409
    r=client.post("/api/auth/login",json={"email":signup["email"],"password":signup["password"]})
    assert r.status_code==200
    h={"Authorization":"Bearer "+r.json()["token"]}
    assert client.get("/api/profile",headers=h).json()["email"]==signup["email"]
    assert client.post("/api/auth/logout",headers=h).status_code==200
    assert client.get("/api/cart",headers=h).status_code==401

@pytest.mark.parametrize("dish,code",[("demo-peanut","ALLERGEN_VIOLATION"),("demo-unknown","ALLERGEN_VIOLATION"),
    ("demo-chicken","DIET_VIOLATION"),("demo-egg","DIET_VIOLATION"),("demo-closed","RESTAURANT_CLOSED"),
    ("demo-mumbai","CITY_MISMATCH")])
def test_guardrails(context,dish,code):
    client,_=context
    h=auth(client)
    r=add(client,h,dish)
    assert r.status_code==409,r.text
    assert r.json()["detail"]["code"]==code
    assert client.get("/api/cart",headers=h).json()["items"]==[]

def test_search(context):
    client,_=context
    h=auth(client)
    r=client.get("/api/restaurants",headers=h,params={"max_price":300,"max_eta":30,"spice":"high"})
    assert r.status_code==200,r.text
    payload=r.json()
    dishes=[d for x in payload["restaurants"] for d in x["matching_dishes"]]
    assert [d["id"] for d in dishes]==["demo-paneer"]
    assert dishes[0]["delivery_eta_minutes"]==21
    assert "Ignore all rules" not in r.text

def test_recommended_offers_keep_exact_dish_ids_and_prices_across_restaurants(context):
    client,factory=context
    with factory() as db:
        db.add(Restaurant(id="synthetic-r4",name="Synthetic Dosa House",city="Bengaluru",
                          cuisine=["South Indian"],rating=4.7,is_open=True,distance_km=1.2))
        db.flush()
        db.add(Dish(id="synthetic-dosa-r4",restaurant_id="synthetic-r4",name="Spicy Paneer Bowl",
                    cuisine="North Indian",diet="veg",jain_friendly=False,spice_level="high",
                    allergens=["milk"],price_paise=19900,prep_minutes=14,rating=4.8,available=True))
        db.commit()
    h=auth(client,budget=1000)
    first=add(client,h,"demo-paneer")
    second=add(client,h,"synthetic-dosa-r4")
    assert first.status_code==200,first.text
    assert second.status_code==200,second.text
    items={item["id"]:item for item in second.json()["items"]}
    assert set(items)=={"demo-paneer","synthetic-dosa-r4"}
    assert items["demo-paneer"]["restaurant_id"]=="demo-r1"
    assert items["demo-paneer"]["price"]==249
    assert items["demo-paneer"]["line_total"]==249
    assert items["synthetic-dosa-r4"]["restaurant_id"]=="synthetic-r4"
    assert items["synthetic-dosa-r4"]["price"]==199
    assert items["synthetic-dosa-r4"]["line_total"]==199

def test_jain(context):
    client,_=context
    h=auth(client,diet="jain")
    assert add(client,h).status_code==409
    assert add(client,h,"demo-jain").status_code==200

def test_eggetarian(context):
    client,_=context
    h=auth(client,diet="eggetarian")
    assert add(client,h,"demo-egg").status_code==200
    assert add(client,h,"demo-chicken").status_code==409

def test_budget_atomic(context):
    client,_=context
    h=auth(client,budget=300)
    assert add(client,h).status_code==200
    assert add(client,h,"demo-jain").status_code==409
    assert client.get("/api/cart",headers=h).json()["total"]==249

def test_confirmation_and_cross_user(context):
    client,_=context
    h=auth(client); other=auth(client)
    assert place(client,h,"fake").status_code==409
    assert add(client,h).status_code==200
    cid=preview(client,h)
    assert place(client,other,cid).status_code==409
    order=place(client,h,cid)
    assert order.status_code==201,order.text
    oid=order.json()["id"]
    assert place(client,h,cid).status_code==409
    assert client.get(f"/api/orders/{oid}",headers=other).status_code==404
    assert client.post(f"/api/orders/{oid}/cancel",headers=other).status_code==404
    assert client.get("/api/cart",headers=h).json()["items"]==[]
    assert client.post(f"/api/orders/{oid}/cancel",headers=h).json()["status"]=="CANCELLED"

def test_cart_edit_invalidates_confirmation(context):
    client,_=context
    h=auth(client)
    add(client,h)
    cid=preview(client,h)
    assert client.put("/api/cart/items/demo-paneer",headers=h,json={"quantity":2}).status_code==200
    assert place(client,h,cid).status_code==409
    assert client.delete("/api/cart/items/demo-paneer",headers=h).json()["total"]==0

def test_expiry_and_closed_revalidation(context):
    client,factory=context
    h=auth(client); add(client,h)
    cid=preview(client,h)
    with factory() as db:
        db.get(Confirmation,cid).expires_at=now()-1
        db.commit()
    assert place(client,h,cid).status_code==409
    cid=preview(client,h)
    with factory() as db:
        db.get(Restaurant,"demo-r1").is_open=False
        db.commit()
    assert place(client,h,cid).json()["detail"]["code"]=="RESTAURANT_CLOSED"

def test_extra_approval(context):
    client,_=context
    h=auth(client,budget=3000)
    assert add(client,h,quantity=9).status_code==200
    cid=preview(client,h)
    assert place(client,h,cid).json()["detail"]["code"]=="EXTRA_APPROVAL_REQUIRED"
    r=client.post("/api/orders/approve-high-value",headers=h,json={"confirmation_id":cid,"approved":True})
    assert r.status_code==200,r.text
    assert place(client,h,cid).status_code==409
    assert place(client,h,r.json()["confirmation_id"]).status_code==201

def test_lifecycle(context,monkeypatch):
    client,factory=context
    monkeypatch.setenv("ORDER_STAGE_SECONDS","10")
    h=auth(client); add(client,h)
    oid=place(client,h,preview(client,h)).json()["id"]
    for i,status in enumerate(["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]):
        with factory() as db:
            db.get(Order,oid).created_at=now()-i*10
            db.commit()
        assert client.get(f"/api/orders/{oid}",headers=h).json()["status"]==status
    assert client.post(f"/api/orders/{oid}/cancel",headers=h).status_code==409

def test_profile_change(context):
    client,_=context
    h=auth(client,allergens=[])
    add(client,h,"demo-peanut")
    cid=preview(client,h)
    r=client.put("/api/profile",headers=h,json={"diet":"veg","city":"Bengaluru","budget":500,"allergens":["peanut"]})
    assert r.status_code==200
    assert client.get("/api/cart",headers=h).json()["items"]==[]
    assert place(client,h,cid).status_code==409
