"""Load normalized JSON/CSV catalogue files. Demo data is intentionally synthetic."""
import argparse
import csv
import json
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select
from .db import Base, engine, SessionLocal
from .models import (Restaurant, RestaurantCharges, Dish, DishIngredients, DishNutrition,
                     DishStock, RestaurantSchedule, CartItem, ManualEvaluationFixture)
from .commerce import OPEN_HOURS_PATTERN, paise
from .schemas import Diet

class RestaurantInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, allow_inf_nan=False)
    id: str = Field(min_length=1,max_length=100)
    name: str = Field(min_length=1,max_length=200)
    city: str
    cuisine: list[str]
    description: str = ""
    rating: float = Field(ge=0,le=5)
    is_open: bool
    open_hours: str | None = Field(default=None, pattern=OPEN_HOURS_PATTERN)
    price_band: int | None = Field(default=None, ge=1, le=4)
    latitude: float | None = Field(default=None,ge=-90,le=90)
    longitude: float | None = Field(default=None,ge=-180,le=180)
    distance_km: float | None = Field(default=None,ge=0)
    delivery_fee: float | None = Field(default=None, ge=0, le=100000)
    packaging_per_item: float | None = Field(default=None, ge=0, le=100000)
    tax_basis_points: int | None = Field(default=None, ge=0, le=10000)

class DishInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, allow_inf_nan=False)
    id: str = Field(min_length=1,max_length=100)
    restaurant_id: str
    name: str = Field(min_length=1,max_length=200)
    cuisine: str = ""
    diet: Diet
    jain_friendly: bool = False
    spice_level: str
    allergens: list[str] | None = None
    price: float = Field(gt=0,le=100000)
    prep_minutes: int = Field(ge=0,le=300)
    rating: float = Field(default=0,ge=0,le=5)
    available: bool = True
    stock: int | None = Field(default=None, ge=0)
    protein_g: float | None = Field(default=None, ge=0, le=1000)
    calories: int | None = Field(default=None, ge=0, le=10000)
    servings: float | None = Field(default=None, gt=0, le=50)
    course: Literal["starter", "main", "dessert", "beverage"] | None = None
    ingredients: list[str] | None = None
    trace_allergens: list[str] | None = None
    description: str = ""

def read_rows(path):
    path=Path(path)
    if path.suffix.lower()==".csv":
        with path.open(encoding="utf-8-sig",newline="") as f:
            rows=list(csv.DictReader(f))
    else:
        with path.open(encoding="utf-8-sig") as f:
            rows=json.load(f)
        if isinstance(rows,dict):
            rows=rows.get("restaurants",rows.get("dishes",rows.get("data")))
    if not isinstance(rows,list):
        raise ValueError(f"Expected a list in {path}")
    return rows

def normalize_row(row, restaurant):
    row=dict(row)
    aliases={"restaurant_id":"id","cuisines":"cuisine","open":"is_open","lat":"latitude","lng":"longitude","lon":"longitude"} if restaurant else {
        "dish_id":"id","menu_item_id":"id","prep_time":"prep_minutes","prep_time_minutes":"prep_minutes","is_jain":"jain_friendly","is_available":"available","diet_type":"diet","veg_type":"diet"}
    for old,new in aliases.items():
        if old in row and new not in row:
            row[new]=row[old]
    for key in ("id","restaurant_id"):
        if key in row:
            row[key]=str(row[key])
    if not restaurant and "diet" not in row and "is_veg" in row:
        is_veg=str(row["is_veg"]).casefold() in {"true","1","yes"}
        row["diet"]="veg" if is_veg else "nonveg"
    if not restaurant and "diet" in row:
        row["diet"]={"vegetarian":"veg","non-veg":"nonveg","non vegetarian":"nonveg","non-vegetarian":"nonveg","egg":"eggetarian"}.get(str(row["diet"]).casefold(),str(row["diet"]).casefold())
    if not restaurant:
        spice = row.get("spice_level")
        if type(spice) is int:
            if not 0 <= spice <= 5:
                raise ValueError("Numeric spice_level must be between 0 and 5")
            row["spice_level"] = str(spice)
        elif (isinstance(spice, str) and spice.strip().lstrip("+-").isdecimal()
              and spice.strip() not in {"0", "1", "2", "3", "4", "5"}):
            raise ValueError("Numeric spice_level must be between 0 and 5")
        # The organizer's empty CSV allergen cell encodes the JSON empty list.
        if "veg_type" in row and row.get("allergens") == "":
            row["allergens"] = []
    for key in ("cuisine",) if restaurant else ("allergens", "ingredients", "trace_allergens"):
        if isinstance(row.get(key),str):
            raw=row[key].strip()
            if not raw and key!="cuisine":
                row[key]=None
            elif raw.startswith("["):
                row[key]=json.loads(raw)
            else:
                row[key]=[x.strip() for x in raw.replace("|",",").replace(";",",").split(",") if x.strip()]
    for key in ("latitude","longitude","distance_km","open_hours","price_band"):
        if row.get(key)=="":
            row[key]=None
    return row

def _validated_catalogue(restaurants, dishes):
    rs=[RestaurantInput.model_validate(normalize_row(row,True)) for row in restaurants]
    ds=[DishInput.model_validate(normalize_row(row,False)) for row in dishes]
    if len({r.id for r in rs})!=len(rs) or len({d.id for d in ds})!=len(ds):
        raise ValueError("Duplicate catalogue identifiers")
    return rs,ds

def _upsert_catalogue(db, rs, ds):
    for r in rs:
        values = r.model_dump()
        delivery = values.pop("delivery_fee")
        packaging = values.pop("packaging_per_item")
        tax = values.pop("tax_basis_points")
        hours = values.pop("open_hours")
        band = values.pop("price_band")
        db.merge(Restaurant(**values))
        if hours is not None or band is not None:
            db.flush()
            db.merge(RestaurantSchedule(restaurant_id=r.id, open_hours=hours, price_band=band))
        elif (schedule := db.get(RestaurantSchedule, r.id)) is not None:
            db.delete(schedule)
        if any(value is not None for value in (delivery, packaging, tax)):
            db.flush()
            db.merge(RestaurantCharges(restaurant_id=r.id, delivery_paise=paise(delivery or 0),
                                       packaging_paise_per_item=paise(packaging or 0), tax_basis_points=tax or 0))
    db.flush()
    for d in ds:
        values=d.model_dump()
        stock=values.pop("stock")
        protein=values.pop("protein_g")
        calories=values.pop("calories")
        servings=values.pop("servings")
        course=values.pop("course")
        ingredients=values.pop("ingredients")
        traces=values.pop("trace_allergens")
        description=values.pop("description")
        values["price_paise"]=paise(values.pop("price"))
        if values["price_paise"] <= 0:
            raise ValueError("Dish price must be at least one paisa")
        db.merge(Dish(**values))
        if ingredients is not None or traces is not None or description:
            db.flush()
            db.merge(DishIngredients(dish_id=d.id, ingredients=ingredients, trace_allergens=traces,
                                     description=description))
        elif (facts := db.get(DishIngredients, d.id)) is not None:
            db.delete(facts)
        if stock is not None:
            db.flush()
            db.merge(DishStock(dish_id=d.id, remaining=stock))
        if any(value is not None for value in (protein, calories, servings, course)):
            db.flush()
            db.merge(DishNutrition(dish_id=d.id,
                protein_mg=paise(protein * 10) if protein is not None else None, calories=calories,
                serving_millis=paise(servings * 10) if servings is not None else None, course=course))
        else:
            nutrition = db.get(DishNutrition, d.id)
            if nutrition is not None:
                db.delete(nutrition)

def load_catalogue(db, restaurants, dishes):
    """Upsert source rows without deleting existing catalogue or user data."""
    rs,ds=_validated_catalogue(restaurants,dishes)
    _upsert_catalogue(db,rs,ds)
    db.commit()
    return len(rs),len(ds)

def replace_catalogue(db, restaurants, dishes):
    """Synchronize an isolated demo catalogue while preserving users and order snapshots.

    A removed dish that is still referenced by a live cart or evaluator fixture is
    a hard stop. The caller can then migrate that reference explicitly instead of
    silently losing cart contents or leaving invalid foreign keys.
    """
    rs,ds=_validated_catalogue(restaurants,dishes)
    target_restaurants={r.id for r in rs}
    target_dishes={d.id for d in ds}
    missing={d.restaurant_id for d in ds}-target_restaurants
    if missing:
        raise ValueError(f"Replacement dishes reference missing restaurants: {', '.join(sorted(missing))}")
    old_dishes=set(db.scalars(select(Dish.id)).all())-target_dishes
    old_restaurants=set(db.scalars(select(Restaurant.id)).all())-target_restaurants

    if old_dishes:
        cart_refs=set(db.scalars(select(CartItem.dish_id).where(CartItem.dish_id.in_(old_dishes))).all())
        fixture_refs=set(db.scalars(select(ManualEvaluationFixture.dish_id).where(
            ManualEvaluationFixture.dish_id.in_(old_dishes))).all())
        if cart_refs or fixture_refs:
            blocked=sorted(cart_refs|fixture_refs)
            raise ValueError("Cannot remove catalogue dishes referenced by active carts or evaluation fixtures: "
                             + ", ".join(blocked))
    if old_restaurants:
        fixture_restaurants=set(db.scalars(select(ManualEvaluationFixture.restaurant_id).where(
            ManualEvaluationFixture.restaurant_id.in_(old_restaurants))).all())
        if fixture_restaurants:
            raise ValueError("Cannot remove restaurants referenced by evaluation fixtures: "
                             + ", ".join(sorted(fixture_restaurants)))

    try:
        _upsert_catalogue(db,rs,ds)
        db.flush()
        for dish_id in sorted(old_dishes):
            db.delete(db.get(Dish,dish_id))
        db.flush()
        for restaurant_id in sorted(old_restaurants):
            db.delete(db.get(Restaurant,restaurant_id))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return len(rs),len(ds)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--restaurants")
    parser.add_argument("--dishes")
    parser.add_argument("--demo",action="store_true")
    args=parser.parse_args()
    if args.demo:
        root=Path(__file__).resolve().parent.parent/"data"
        args.restaurants=root/"demo_restaurants.json"
        args.dishes=root/"demo_dishes.json"
    if not args.restaurants or not args.dishes:
        parser.error("Provide --restaurants and --dishes, or --demo")
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        r,d=replace_catalogue(db,read_rows(args.restaurants),read_rows(args.dishes)) if args.demo else load_catalogue(
            db,read_rows(args.restaurants),read_rows(args.dishes))
    print(f"Imported {r} restaurants and {d} dishes")

if __name__=="__main__":
    main()
