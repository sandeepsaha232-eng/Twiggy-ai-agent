import os
import secrets
from contextlib import asynccontextmanager
from typing import Annotated
from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import select, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from . import commerce as c
from .db import Base, engine, get_db
from .models import User, Dish, CartItem, Order, Token, now
from .schemas import Profile, Signup, Login, AddItem, SetQuantity, PlaceOrder, HighValueApproval, Diet
from .security import current_user, issue_token, password_hash, verify_password, bearer, digest

@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    yield

app = FastAPI(title="Twiggy Commerce API", version="0.1.0", lifespan=lifespan)
Db = Annotated[Session, Depends(get_db)]
Auth = Annotated[User, Depends(current_user)]

def apply_profile(user, p):
    for key in ("diet","allergens","city","address","latitude","longitude"):
        setattr(user, key, getattr(p,key))
    user.budget_paise = c.paise(p.budget)

def profile_view(u):
    return {"id":u.id,"name":u.name,"email":u.email,"diet":u.diet,"allergens":u.allergens,"city":u.city,
            "address":u.address,"latitude":u.latitude,"longitude":u.longitude,"budget":c.rupees(u.budget_paise)}

@app.get("/health")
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
    token=issue_token(db,u)
    db.commit()
    return {"token":token}

@app.get("/api/profile")
def get_profile(user: Auth):
    return profile_view(user)

@app.put("/api/profile")
def update_profile(p: Profile, db: Db, user: Auth):
    apply_profile(user,p)
    user.cart_version += 1
    db.flush()
    # A profile update must not leave prohibited items in the cart.
    for item in db.scalars(select(CartItem).where(CartItem.user_id == user.id)):
        dish = db.get(Dish,item.dish_id)
        from .models import Restaurant
        restaurant = db.get(Restaurant,dish.restaurant_id)
        if c.compatible(user,dish) or restaurant.city.casefold() != user.city.casefold():
            db.delete(item)
    db.commit()
    return profile_view(user)

@app.get("/api/restaurants")
def search(db: Db, user: Auth, cuisine: str | None=None, diet: Diet | None=None,
           max_price: float | None=Query(None,ge=0), min_rating: float | None=Query(None,ge=0,le=5),
           max_eta: int | None=Query(None,ge=0), spice: str | None=None, query: str | None=None,
           allergens: list[str] | None=Query(None), include_closed: bool=False,
           limit: int=Query(50,ge=1,le=120), offset: int=Query(0,ge=0)):
    return c.search_restaurants(db,user,cuisine=cuisine,diet=diet,max_price=max_price,min_rating=min_rating,
                                max_eta=max_eta,spice=spice,query=query,allergens=allergens,
                                include_closed=include_closed,limit=limit,offset=offset)

@app.get("/api/restaurants/{restaurant_id}")
def restaurant(restaurant_id: str, db: Db, user: Auth):
    return c.restaurant_view(user,c.get_restaurant(db,user,restaurant_id))

@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, db: Db, user: Auth, diet: Diet | None=None,
         max_price: float | None=Query(None,ge=0), max_eta: int | None=Query(None,ge=0),
         spice: str | None=None, allergens: list[str] | None=Query(None)):
    r=c.get_restaurant(db,user,restaurant_id)
    dishes=db.scalars(select(Dish).where(Dish.restaurant_id==r.id)).all()
    return {"restaurant":c.restaurant_view(user,r), "dishes":[c.dish_view(user,r,d) for d in dishes
        if c.dish_matches(user,r,d,diet=diet,max_price=max_price,max_eta=max_eta,spice=spice,allergens=allergens)]}

@app.get("/api/cart")
def view_cart(db: Db, user: Auth):
    return c.cart_snapshot(db,user)

@app.post("/api/cart/items")
def add_item(p: AddItem, db: Db, user: Auth):
    return c.change_cart(db,user,p.dish_id,p.quantity,increment=True)

@app.put("/api/cart/items/{dish_id}")
def update_item(dish_id: str, p: SetQuantity, db: Db, user: Auth):
    return c.change_cart(db,user,dish_id,p.quantity)

@app.delete("/api/cart/items/{dish_id}")
def remove_item(dish_id: str, db: Db, user: Auth):
    return c.change_cart(db,user,dish_id,0)

@app.delete("/api/cart")
def clear_cart(db: Db, user: Auth):
    db.execute(delete(CartItem).where(CartItem.user_id==user.id))
    user.cart_version += 1
    db.commit()
    return c.cart_snapshot(db,user)

@app.post("/api/orders/preview")
def preview(db: Db, user: Auth):
    return c.preview(db,user)

@app.post("/api/orders/approve-high-value")
def extra_approval(p: HighValueApproval, db: Db, user: Auth):
    return c.approve_high_value(db,user,p.confirmation_id)

@app.post("/api/orders", status_code=201)
def place(p: PlaceOrder, db: Db, user: Auth):
    return c.place_order(db,user,p.confirmation_id)

@app.get("/api/orders")
def orders(db: Db, user: Auth):
    return {"orders":[c.order_view(o) for o in db.scalars(select(Order).where(Order.user_id==user.id).order_by(Order.created_at.desc()))]}

@app.get("/api/orders/{order_id}")
def track(order_id: str, db: Db, user: Auth):
    return c.order_view(c.owned_order(db,user,order_id))

@app.post("/api/orders/{order_id}/cancel")
def cancel(order_id: str, db: Db, user: Auth):
    o=c.owned_order(db,user,order_id)
    status=c.order_view(o)["status"]
    if status=="CANCELLED":
        return c.order_view(o)
    if status not in {"PLACED","ACCEPTED","PREPARING"}:
        c.fail("CANCELLATION_NOT_ALLOWED","Order has already left the restaurant")
    o.cancelled_at=now()
    db.commit()
    return c.order_view(o)
