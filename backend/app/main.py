import os
import asyncio
import logging
import secrets
from contextlib import asynccontextmanager
from typing import Annotated
from fastapi.responses import JSONResponse
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from starlette.concurrency import run_in_threadpool
from sqlalchemy import select, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from . import commerce as c, payments
from .db import Base, engine, get_db, request_session
from .models import User, Dish, CartItem, Order, SavedAddress, Token, FoodMemoryAccess, now
from .schemas import Profile, Signup, Login, BudgetUpdate, AddItem, SetQuantity, PlaceOrder, HighValueApproval, Diet, SavedAddressInput, TestPaymentCheckout, FoodFeedback, FoodMemoryAccessRequest
from . import food_memory
from .security import current_user, issue_token, password_hash, verify_password, bearer, digest
from .mcp_server import mcp
from .db import SessionLocal
from .manual_eval import seed_evaluation_user

def initialize_database():
    Base.metadata.create_all(engine)
    if os.getenv("AUTO_SEED_SYNTHETIC","true").lower()=="true":
        from .models import Restaurant
        from .catalogue import generate
        from .seed import load_catalogue
        with SessionLocal() as db:
            if not db.scalar(select(Restaurant.id).limit(1)):
                load_catalogue(db,*generate())


@asynccontextmanager
async def lifespan(app):
    app.state.database_ready = False
    defer_database = os.getenv("RENDER", "").lower() == "true"

    async def initialize():
        await asyncio.to_thread(initialize_database)
        app.state.database_ready = True

    async def initialize_and_schedule():
        try:
            await initialize()
        except Exception:
            logging.exception("Database initialization failed")
            return
        await scheduler()

    if not defer_database:
        await initialize()

    async def scheduler():
        from .features import dispatch_due
        def tick():
            with SessionLocal() as db: dispatch_due(db)
        while True:
            try: await asyncio.to_thread(tick)
            except Exception: logging.exception("Schedule dispatch failed")
            await asyncio.sleep(5)
    async with mcp.session_manager.run():
        task = asyncio.create_task(initialize_and_schedule() if defer_database else scheduler())
        try: yield
        finally:
            task.cancel()
            try: await task
            except asyncio.CancelledError: pass

mcp_app = mcp.streamable_http_app()
app = FastAPI(title="Twiggy Commerce API", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def require_database_ready(request: Request, call_next):
    if not getattr(request.app.state, "database_ready", True):
        return JSONResponse({"status": "initializing"}, status_code=503)
    return await call_next(request)


Db = Annotated[Session, Depends(get_db)]
Auth = Annotated[User, Depends(current_user)]

def apply_profile(user, p, *, set_budget=True):
    for key in ("diet","allergens","city","address","latitude","longitude"):
        setattr(user, key, getattr(p,key))
    if set_budget:
        user.budget_paise = c.paise(p.budget)

def profile_view(u):
    return {"id":u.id,"name":u.name,"email":u.email,"diet":u.diet,"allergens":u.allergens,"city":u.city,
            "address":u.address,"latitude":u.latitude,"longitude":u.longitude,"budget":c.rupees(u.budget_paise)}

@app.api_route("/health", methods=["GET", "HEAD"])
def health():
    return {"status":"ok"}

@app.post("/api/auth/signup", status_code=201)
def signup(p: Signup, db: Db):
    u = User(email=p.email.casefold(), name=p.name, password_hash=password_hash(p.password))
    apply_profile(u,p)
    db.add(u)
    try:
        db.flush()
        token = issue_token(db,u)
        db.commit()
    except IntegrityError:
        db.rollback()
        c.fail("EMAIL_EXISTS","Email already registered")
    return {"token":token,"user":profile_view(u)}

@app.post("/api/auth/login")
def login(p: Login, db: Db):
    u = db.scalar(select(User).where(User.email == p.email.casefold()))
    if not u or not verify_password(p.password,u.password_hash):
        raise HTTPException(401,"Invalid email or password")
    token = issue_token(db,u)
    db.commit()
    return {"token":token,"user":profile_view(u)}

@app.post("/api/auth/logout")
def logout(db: Db, user: Auth, credentials=Depends(bearer)):
    db.execute(delete(Token).where(Token.digest == digest(credentials.credentials)))
    db.commit()
    return {"ok":True}

@app.post("/api/eval/token", status_code=200)
def eval_token(p: Profile, db: Db):
    if os.getenv("ENABLE_EVAL_TOKEN","true").lower() != "true":
        raise HTTPException(404,"Not found")
    u = User(email=f"eval-{secrets.token_hex(16)}@example.invalid",name="Evaluation user",password_hash="disabled")
    apply_profile(u,p)
    db.add(u)
    db.flush()
    seed_evaluation_user(db,u)
    token=issue_token(db,u)
    db.commit()
    return {"token":token}

@app.get("/api/profile")
def get_profile(user: Auth):
    return profile_view(user)

@app.get("/api/food-memory")
def get_food_memory(db: Db, user: Auth, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"preferences": food_memory.list_preferences(db, user)}

@app.post("/api/food-memory")
def record_food_memory(p: FoodFeedback, db: Db, user: Auth, response: Response):
    response.headers["Cache-Control"] = "no-store"
    result = food_memory.save_preference(db, user, p.kind, p.value, p.sentiment)
    db.commit()
    return result

@app.delete("/api/food-memory/{preference_id}", status_code=204)
def remove_food_memory(preference_id: str, db: Db, user: Auth):
    food_memory.delete_preference(db, user, preference_id)
    db.commit()
    return Response(status_code=204, headers={"Cache-Control": "no-store"})

@app.get("/api/food-memory/search")
def search_food_memory(db: Db, user: Auth, response: Response,
                       q: str = Query(min_length=1, max_length=500),
                       limit: int = Query(5, ge=1, le=50)):
    response.headers["Cache-Control"] = "no-store"
    return {"matches": food_memory.search_preferences(db, user, q, limit)}

@app.get("/api/food-memory/export")
def export_food_memory(db: Db, user: Auth):
    import json
    rows = food_memory.export_chunks(db, user)
    body = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    return Response(body, media_type="application/x-ndjson", headers={
        "Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="twiggy-food-memory.jsonl"'
    })

@app.post("/api/food-memory/access", status_code=201)
def grant_food_memory_access(p: FoodMemoryAccessRequest, db: Db, user: Auth, response: Response):
    secret = secrets.token_urlsafe(32)
    access = FoodMemoryAccess(digest=digest(secret), user_id=user.id, team=p.team,
                              expires_at=now() + p.days * 86400)
    db.add(access)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"id": access.id, "token": secret, "team": access.team, "expires_at": access.expires_at}

@app.get("/api/food-memory/access")
def list_food_memory_access(db: Db, user: Auth, response: Response):
    response.headers["Cache-Control"] = "no-store"
    rows = db.scalars(select(FoodMemoryAccess).where(FoodMemoryAccess.user_id == user.id)).all()
    return {"access": [{"id": row.id, "team": row.team, "expires_at": row.expires_at} for row in rows]}

@app.delete("/api/food-memory/access/{access_id}", status_code=204)
def revoke_food_memory_access(access_id: str, db: Db, user: Auth):
    db.execute(delete(FoodMemoryAccess).where(
        FoodMemoryAccess.id == access_id, FoodMemoryAccess.user_id == user.id))
    db.commit()
    return Response(status_code=204, headers={"Cache-Control": "no-store"})

@app.get("/api/integrations/food-memory")
def integration_food_memory(db: Db, response: Response, credentials=Depends(bearer),
                            q: str | None = Query(None, min_length=1, max_length=500),
                            limit: int = Query(5, ge=1, le=50)):
    access = db.scalar(select(FoodMemoryAccess).where(
        FoodMemoryAccess.digest == digest(credentials.credentials))) if credentials else None
    if not access or access.expires_at <= now():
        raise HTTPException(401, "Valid read-only food-memory access required.",
                            headers={"WWW-Authenticate": "Bearer"})
    user = db.get(User, access.user_id)
    if not user:
        raise HTTPException(401, "Unknown user.")
    response.headers["Cache-Control"] = "no-store"
    results = (food_memory.search_preferences(db, user, q, limit) if q
               else food_memory.list_preferences(db, user))
    return {"subject_id": user.id, "preferences": results}

@app.put("/api/profile")
def update_profile(p: Profile, db: Db, user: Auth):
    apply_profile(user,p,set_budget="budget" in p.model_fields_set)
    user.cart_version += 1
    db.flush()
    # A profile update must not leave prohibited items in the cart.
    c.remove_incompatible_cart_items(db, user)
    db.commit()
    return profile_view(user)

@app.put("/api/profile/addresses/{label}")
def save_address(label: str, p: SavedAddressInput, db: Db, user: Auth):
    label = label.strip().casefold()
    if not 1 <= len(label) <= 50:
        c.fail("INVALID_ADDRESS_LABEL", "Use an address label between 1 and 50 characters.", 400)
    db.merge(SavedAddress(user_id=user.id,label=label,city=user.city,address=p.address))
    db.commit()
    return {"label":label,"city":user.city}

@app.patch("/api/profile/budget")
def update_budget(p: BudgetUpdate, db: Db, user: Auth):
    user.budget_paise = c.paise(p.budget)
    budget = c.rupees(user.budget_paise)
    policy = c.policy(db, user)
    if policy and policy.rules.get("max_total") is not None:
        policy.rules = {**policy.rules, "max_total": budget}
    user.cart_version += 1
    db.flush()
    cart = c.cart_snapshot(db, user)
    if cart["total"] > cart["budget"]:
        c.fail("BUDGET_EXCEEDED", "Set a budget that covers your cart, or remove an item first.")
    db.commit()
    return cart

@app.get("/api/restaurants")
def search(db: Db, user: Auth, cuisine: str | None=None, diet: Diet | None=None,
           max_price: float | None=Query(None,ge=0), min_rating: float | None=Query(None,ge=0,le=5),
           min_dish_rating: float | None=Query(None,ge=0,le=5),
           max_eta: int | None=Query(None,ge=0), spice: str | None=None, query: str | None=None,
           allergens: list[str] | None=Query(None), exclude_ingredients: list[str] | None=Query(None), include_closed: bool=False,
           limit: int=Query(50,ge=1,le=120), offset: int=Query(0,ge=0)):
    return c.search_restaurants(db,user,cuisine=cuisine,diet=diet,max_price=max_price,min_rating=min_rating,
                                max_eta=max_eta,spice=spice,query=query,allergens=allergens,
                                min_dish_rating=min_dish_rating,exclude_ingredients=exclude_ingredients,
                                include_closed=include_closed,limit=limit,offset=offset)

@app.get("/api/restaurants/{restaurant_id}")
def restaurant(restaurant_id: str, db: Db, user: Auth):
    return c.restaurant_view(user,c.get_restaurant(db,user,restaurant_id))

@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, db: Db, user: Auth, diet: Diet | None=None,
         max_price: float | None=Query(None,ge=0), max_eta: int | None=Query(None,ge=0),
         spice: str | None=None, allergens: list[str] | None=Query(None), exclude_ingredients: list[str] | None=Query(None)):
    r=c.get_restaurant(db,user,restaurant_id)
    dishes=db.scalars(select(Dish).where(Dish.restaurant_id==r.id)).all()
    return {"restaurant":c.restaurant_view(user,r), "dishes":[c.dish_view(user,r,d) for d in dishes
        if c.dish_matches(user,r,d,diet=diet,max_price=max_price,max_eta=max_eta,spice=spice,allergens=allergens,
                          exclude_ingredients=exclude_ingredients)]}

@app.get("/api/cart")
def view_cart(db: Db, user: Auth):
    return c.cart_snapshot(db,user)

@app.post("/api/cart/items")
def add_item(p: AddItem, db: Db, user: Auth):
    return c.change_cart(db,user,p.dish_id,p.quantity,increment=True)

@app.put("/api/cart/items/{dish_id}")
def update_item(dish_id: str, p: SetQuantity, db: Db, user: Auth):
    return c.change_cart(db,user,dish_id,p.quantity,expected_version=p.expected_version)

@app.delete("/api/cart/items/{dish_id}")
def remove_item(dish_id: str, db: Db, user: Auth):
    return c.change_cart(db,user,dish_id,0)

@app.delete("/api/cart")
def clear_cart(db: Db, user: Auth):
    db.execute(delete(CartItem).where(CartItem.user_id==user.id))
    c.clear_feast_binding(db, user)
    c.discard_recovery_cart(db, user)
    user.cart_version += 1
    db.commit()
    return c.cart_snapshot(db,user)

@app.post("/api/orders/preview")
def preview(db: Db, user: Auth):
    return {**c.preview(db,user), "stripe_test_payment": payments.enabled()}

@app.post("/api/orders/approve-high-value")
def extra_approval(p: HighValueApproval, db: Db, user: Auth):
    return c.approve_high_value(db,user,p.confirmation_id)

@app.post("/api/orders", status_code=201)
def place(p: PlaceOrder, db: Db, user: Auth,
          idempotency_key: Annotated[str | None, Header(min_length=1, max_length=128)] = None):
    return c.place_order(db,user,p.confirmation_id,idempotency_key=idempotency_key)

@app.get("/api/orders")
def orders(db: Db, user: Auth):
    return {"orders":[c.order_view(o) for o in db.scalars(select(Order).where(Order.user_id==user.id).order_by(Order.created_at.desc()))]}

@app.get("/api/orders/{order_id}")
def track(order_id: str, db: Db, user: Auth):
    return c.order_view(c.owned_order(db,user,order_id))

@app.post("/api/orders/{order_id}/cancel")
def cancel(order_id: str, db: Db, user: Auth):
    return payments.cancel_order(db,user,order_id)

@app.post("/api/payments/checkout")
def pay(p: TestPaymentCheckout, db: Db, user: Auth,
        idempotency_key: Annotated[str | None, Header(min_length=1, max_length=128)] = None):
    return payments.start(db,user,p.confirmation_id,p.card,idempotency_key)

@app.post("/api/payments/{payment_id}/reconcile")
def reconcile_payment(payment_id: str, db: Db, user: Auth):
    payments.require_enabled()
    return payments.advance(db,user,payments.owned(db,user,payment_id))

@app.post("/api/payments/{payment_id}/cancel")
def cancel_payment(payment_id: str, db: Db, user: Auth):
    return payments.cancel(db,user,payments.owned(db,user,payment_id))

@app.post("/api/payments/webhook")
async def stripe_webhook(request: Request, stripe_signature: Annotated[str, Header()] = ""):
    payments.require_enabled()
    raw = await request.body()
    event = payments.verify_webhook(raw, stripe_signature, os.getenv("STRIPE_WEBHOOK_SECRET"))
    async with request_session(SessionLocal) as db:
        return await run_in_threadpool(payments.webhook,db,event)

from fastapi.responses import Response
from typing import Literal
from . import features as f
from .schemas import CartRules,Coupon,ScheduleOrder,FeastCreate,GuardianReport,GuardianAccept,MealPlan
from .meal_plans import plan_meal
from .models import ScheduledOrder,Feast,Recovery

@app.put("/api/cart/constraints")
def constraints(p: CartRules,db: Db,user: Auth):
    return f.set_rules(db,user,p.model_dump(exclude_none=True))

@app.get("/api/value")
def values(db: Db,user: Auth):
    return f.value_quote(db,user)

@app.post("/api/meal-plan")
def meal_plan(p: MealPlan, db: Db, user: Auth):
    return plan_meal(db, user, p)

@app.put("/api/cart/coupon")
def apply_coupon(p: Coupon,db: Db,user: Auth):
    return f.coupon(db,user,p.code)

@app.get("/api/portions")
def smart_portions(user: Auth,people: int=Query(1,ge=1,le=100),servings_per_item: float=Query(1,gt=0,le=20),appetite: Literal["light","regular","hearty"]="regular"):
    return f.portions(people,servings_per_item,appetite)

@app.post("/api/calendar/orders",status_code=201)
def schedule_order(p: ScheduleOrder,db: Db,user: Auth):
    return f.schedule(db,user,p.confirmation_id,p.due_at,delivery_local=p.delivery_local,timezone_name=p.timezone)

@app.get("/api/calendar/orders")
def schedules(db: Db,user: Auth):
    return {"schedules":[f.scheduled_view(s) for s in db.scalars(select(ScheduledOrder).where(ScheduledOrder.user_id==user.id))]}

@app.post("/api/calendar/orders/{sid}/cancel")
def cancel_scheduled(sid: str,db: Db,user: Auth):
    s=f.owned_schedule(db,user,sid)
    if s.status!="SCHEDULED": c.fail("INVALID_STATUS","Schedule already processed")
    s.status="CANCELLED";db.commit()
    return f.scheduled_view(s)

@app.get("/api/calendar/orders/{sid}/ics")
def get_ics(sid: str,db: Db,user: Auth):
    return Response(f.calendar_text(f.owned_schedule(db,user,sid)),media_type="text/calendar",headers={"Content-Disposition":"attachment; filename=twiggy-order.ics"})

@app.post("/api/feast",status_code=201)
def create_group(p: FeastCreate,db: Db,user: Auth):
    return f.create_feast(db,user,p.title,p.budget)

@app.post("/api/feast/{fid}/join")
def join_group(fid: str,db: Db,user: Auth):
    return f.join_feast(db,user,fid)

@app.get("/api/feast/{fid}")
def get_group(fid: str,db: Db,user: Auth):
    return f.feast_view(f.find_feast(db,user,fid))

@app.put("/api/feast/{fid}/selection")
def group_select(fid: str,p: AddItem,db: Db,user: Auth):
    return f.select_feast(db,user,fid,p.dish_id,p.quantity)

@app.get("/api/feast/{fid}/optimize")
def group_optimize(fid: str,db: Db,user: Auth):
    return f.optimize_feast(db,user,fid)

@app.get("/api/guardian")
def guardian(db: Db,user: Auth):
    return f.monitor(db,user)

@app.post("/api/guardian/{oid}/report")
def report(oid: str,p: GuardianReport,db: Db,user: Auth):
    return f.guardian_report(db,user,oid,p.reason)

@app.post("/api/guardian/recovery/{rid}/prepare")
def recover(rid: str,p: GuardianAccept,db: Db,user: Auth):
    return f.prepare_recovery(db,user,rid,p.dish_id)

# Agent and frontend routes are registered before the MCP catch-all mount.
from fastapi.responses import StreamingResponse,FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
import json
from .agent import run_turn,identity,AgentError
from .schemas import ChatInput

@app.post("/api/genie/chat")
async def genie_chat(p: ChatInput, credentials=Depends(bearer)):
    if not credentials: raise HTTPException(401,"Bearer token required")
    try: identity(credentials.credentials)
    except AgentError: raise HTTPException(401,"Invalid or expired token")
    queue=asyncio.Queue()
    async def worker():
        try:
            result=await run_turn(credentials.credentials,p.message,queue.put)
            for chunk in result["reply"].split(" "):
                await queue.put({"type":"delta","text":chunk+" "})
            await queue.put({"type":"done",**result})
        except Exception:
            logging.exception("Genie chat failed")
            await queue.put({"type":"error","message":"Could not connect to the Genie service. Check your order history before retrying."})
        finally: await queue.put(None)
    async def events():
        task=asyncio.create_task(worker())
        try:
            while True:
                event=await queue.get()
                if event is None:break
                yield "data: "+json.dumps(event,ensure_ascii=False)+"\n\n"
        finally:
            if not task.done():task.cancel()
    return StreamingResponse(events(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@app.get("/api/orders/{order_id}/events")
async def order_events(order_id:str,credentials=Depends(bearer)):
    if not credentials:raise HTTPException(401,"Bearer token required")
    try: uid=identity(credentials.credentials)
    except AgentError:raise HTTPException(401,"Invalid token")
    with SessionLocal() as db:
        order=db.scalar(select(Order).where(Order.id==order_id,Order.user_id==uid))
        if not order:raise HTTPException(404,"Order not found")
    async def events():
        previous=None
        for _ in range(240):
            with SessionLocal() as db:
                o=db.scalar(select(Order).where(Order.id==order_id,Order.user_id==uid))
                if not o:break
                status=c.order_view(o)
            if status["status"]!=previous:
                previous=status["status"];yield "data: "+json.dumps(status)+"\n\n"
            if previous in {"DELIVERED","CANCELLED"}:break
            await asyncio.sleep(2)
    return StreamingResponse(events(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

WEB=Path(__file__).resolve().parent.parent/"web"
LANDING = WEB.parent.parent / "Landing-page-frontend" / "dist"
landing_index = LANDING / "index.html"
has_landing = landing_index.is_file() and (LANDING / "landing-assets").is_dir() and (LANDING / "src" / "assets").is_dir()

@app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
def web_home():
    return FileResponse(landing_index if has_landing else WEB / "index.html")

@app.get("/genie", include_in_schema=False)
def genie_home():
    return FileResponse(WEB/"index.html")

app.mount("/assets",StaticFiles(directory=WEB,check_dir=False),name="assets")
if has_landing:
    app.mount("/landing-assets", StaticFiles(directory=LANDING / "landing-assets"), name="landing-assets")
    app.mount("/src/assets", StaticFiles(directory=LANDING / "src" / "assets"), name="landing-images")
@app.post("/api/feast/{fid}/prepare-cart")
def feast_cart(fid:str,db:Db,user:Auth):
    return f.prepare_feast_cart(db,user,fid)

@app.post("/api/genie/reset")
async def reset_chat(credentials=Depends(bearer)):
    from .agent import USER_LOCKS,load,save
    if not credentials:raise HTTPException(401,"Bearer token required")
    try:uid=identity(credentials.credentials)
    except AgentError:raise HTTPException(401,"Invalid token")
    async with USER_LOCKS.setdefault(uid,asyncio.Lock()):
        confirmation = load(uid).get("checkout_uncertain")
        save(uid, {"checkout_uncertain": confirmation} if confirmation else {})
    return {"ok":True}

app.mount("/",mcp_app)
