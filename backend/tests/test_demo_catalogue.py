from collections import defaultdict
from math import ceil

import pytest
from sqlalchemy.orm import sessionmaker

from app.catalogue import generate
from app.db import Base, make_engine
from app.models import CartItem, Confirmation, Dish, Order, Restaurant, User
from app.seed import load_catalogue, replace_catalogue


def test_demo_seed_has_ten_dishes_with_two_restaurant_offers_each():
    restaurants, dishes = generate()
    restaurant_by_id = {restaurant["id"]: restaurant for restaurant in restaurants}
    offers = defaultdict(list)
    for dish in dishes:
        offers[dish["name"]].append(dish)

    assert len(restaurants) == 10
    assert len(dishes) == 20
    assert len(offers) == 10
    assert set(offers) == {
        "Chole Bhature", "Paneer Tikka", "Veg Biryani", "Masala Dosa", "Veg Momos",
        "Dal Makhani", "Hakka Noodles", "Margherita Pizza", "Chicken Biryani", "Chicken Tikka",
    }
    for rows in offers.values():
        assert len(rows) == 2
        assert len({row["restaurant_id"] for row in rows}) == 2
        assert len({row["price"] for row in rows}) == 2
        assert len({row["rating"] for row in rows}) == 2
        assert len({restaurant_by_id[row["restaurant_id"]]["rating"] for row in rows}) == 2
        assert len({row["prep_minutes"] + ceil(restaurant_by_id[row["restaurant_id"]]["distance_km"] / 20 * 60)
                    for row in rows}) == 2


def test_catalogue_sync_preserves_accounts_orders_and_kept_cart_items(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path/'demo-preserve.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    restaurants, dishes = generate()
    legacy_restaurant = {
        "id": "legacy-demo-restaurant", "name": "Old Demo Kitchen", "city": "Bengaluru",
        "cuisine": ["Indian"], "rating": 4.0, "is_open": True,
    }
    legacy_dish = {
        "id": "legacy-demo-dish", "restaurant_id": legacy_restaurant["id"],
        "name": "Old demo dish", "diet": "veg", "spice_level": "low", "allergens": [],
        "price": 100, "prep_minutes": 10, "rating": 4.0,
    }
    with factory() as db:
        load_catalogue(db, restaurants + [legacy_restaurant], dishes + [legacy_dish])
        user = User(id="preserved-user", email="preserved@example.invalid", name="Demo user",
                    password_hash="unused", city="Bengaluru", address="Synthetic address",
                    diet="veg", allergens=[], budget_paise=100_000)
        confirmation = Confirmation(id="preserved-confirmation", user_id=user.id, cart_version=0,
                                    snapshot_hash="fixture", expires_at=4_000_000_000)
        db.add(user)
        db.flush()
        db.add(confirmation)
        db.flush()
        db.add(CartItem(user_id=user.id, dish_id="demo-light-d01a", quantity=2))
        db.add(Order(id="preserved-order", user_id=user.id, confirmation_id=confirmation.id,
                     items=[{"id": legacy_dish["id"], "name": legacy_dish["name"], "quantity": 1}],
                     total_paise=10_000, city=user.city, address=user.address))
        db.commit()

        assert replace_catalogue(db, restaurants, dishes) == (10, 20)
        assert db.get(User, "preserved-user") is not None
        assert db.get(Order, "preserved-order").items[0]["id"] == "legacy-demo-dish"
        assert db.get(CartItem, ("preserved-user", "demo-light-d01a")).quantity == 2
        assert db.get(Dish, "legacy-demo-dish") is None
        assert db.get(Restaurant, "legacy-demo-restaurant") is None
        assert db.query(Restaurant).count() == 10
        assert db.query(Dish).count() == 20
    engine.dispose()


def test_catalogue_sync_refuses_to_delete_a_dish_still_in_a_cart(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path/'demo-cart-guard.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    old_restaurant = {
        "id": "legacy-demo-restaurant", "name": "Old Demo Kitchen", "city": "Bengaluru",
        "cuisine": ["Indian"], "rating": 4.0, "is_open": True,
    }
    old_dish = {
        "id": "legacy-demo-dish", "restaurant_id": old_restaurant["id"],
        "name": "Old demo dish", "diet": "veg", "spice_level": "low", "allergens": [],
        "price": 100, "prep_minutes": 10, "rating": 4.0,
    }
    with factory() as db:
        load_catalogue(db, [old_restaurant], [old_dish])
        user = User(id="cart-user", email="cart@example.invalid", name="Demo user",
                    password_hash="unused", city="Bengaluru", address="Synthetic address",
                    diet="veg", allergens=[], budget_paise=100_000)
        db.add(user)
        db.flush()
        db.add(CartItem(user_id=user.id, dish_id=old_dish["id"], quantity=1))
        db.commit()

        with pytest.raises(ValueError, match="active carts"):
            replace_catalogue(db, *generate())

        assert db.get(User, "cart-user") is not None
        assert db.get(CartItem, ("cart-user", "legacy-demo-dish")).quantity == 1
        assert db.get(Dish, "legacy-demo-dish") is not None
        assert db.get(Restaurant, "legacy-demo-restaurant") is not None
    engine.dispose()
