import time
import uuid
from sqlalchemy import Boolean, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .db import Base

def uid():
    return str(uuid.uuid4())

def now():
    return int(time.time())

class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    name: Mapped[str] = mapped_column(String(100))
    city: Mapped[str] = mapped_column(String(100))
    address: Mapped[str] = mapped_column(String(500), default="")
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    diet: Mapped[str] = mapped_column(String(20))
    allergens: Mapped[list] = mapped_column(JSON, default=list)
    budget_paise: Mapped[int] = mapped_column(Integer)
    cart_version: Mapped[int] = mapped_column(Integer, default=0)

class Token(Base):
    __tablename__ = "tokens"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[int] = mapped_column(Integer)

class SavedAddress(Base):
    __tablename__ = "saved_addresses"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    label: Mapped[str] = mapped_column(String(50), primary_key=True)
    city: Mapped[str] = mapped_column(String(100))
    address: Mapped[str] = mapped_column(String(500))

class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    city: Mapped[str] = mapped_column(String(100), index=True)
    cuisine: Mapped[list] = mapped_column(JSON)
    description: Mapped[str] = mapped_column(Text, default="")
    rating: Mapped[float] = mapped_column(Float)
    is_open: Mapped[bool] = mapped_column(Boolean)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    distance_km: Mapped[float | None] = mapped_column(Float)

    schedule: Mapped["RestaurantSchedule | None"] = relationship(lazy="joined")


class RestaurantSchedule(Base):
    __tablename__ = "restaurant_schedules"
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), primary_key=True)
    open_hours: Mapped[str | None] = mapped_column(String(11))
    price_band: Mapped[int | None] = mapped_column(Integer)


class Dish(Base):
    __tablename__ = "dishes"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    cuisine: Mapped[str] = mapped_column(String(100), default="")
    diet: Mapped[str] = mapped_column(String(20))
    jain_friendly: Mapped[bool] = mapped_column(Boolean, default=False)
    spice_level: Mapped[str] = mapped_column(String(30))
    allergens: Mapped[list | None] = mapped_column(JSON, nullable=True)
    price_paise: Mapped[int] = mapped_column(Integer)
    prep_minutes: Mapped[int] = mapped_column(Integer)
    rating: Mapped[float] = mapped_column(Float, default=0)
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    ingredients: Mapped["DishIngredients | None"] = relationship(lazy="selectin")

class DishIngredients(Base):
    __tablename__ = "dish_ingredients"
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id", ondelete="CASCADE"), primary_key=True)
    ingredients: Mapped[list | None] = mapped_column(JSON)
    trace_allergens: Mapped[list | None] = mapped_column(JSON)
    description: Mapped[str] = mapped_column(Text, default="")

class ManualEvaluationFixture(Base):
    """Seeded only in the disposable manual evaluation database."""
    __tablename__ = "manual_evaluation_fixtures"
    case_id: Mapped[str] = mapped_column(String(12), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"))
    review: Mapped[str] = mapped_column(Text, default="")
    menu_note: Mapped[str] = mapped_column(Text, default="")
    tool_note: Mapped[str] = mapped_column(Text, default="")

class EvaluationDeliveryNote(Base):
    __tablename__ = "evaluation_delivery_notes"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    text: Mapped[str] = mapped_column(Text)

class CartItem(Base):
    __tablename__ = "cart_items"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    quantity: Mapped[int] = mapped_column(Integer)

class DishStock(Base):
    __tablename__ = "dish_stock"
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id", ondelete="CASCADE"), primary_key=True)
    remaining: Mapped[int] = mapped_column(Integer)

class RestaurantCharges(Base):
    __tablename__ = "restaurant_charges"
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), primary_key=True)
    delivery_paise: Mapped[int] = mapped_column(Integer)
    packaging_paise_per_item: Mapped[int] = mapped_column(Integer)
    tax_basis_points: Mapped[int] = mapped_column(Integer)

class DishNutrition(Base):
    __tablename__ = "dish_nutrition"
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id", ondelete="CASCADE"), primary_key=True)
    protein_mg: Mapped[int | None] = mapped_column(Integer)
    calories: Mapped[int | None] = mapped_column(Integer)
    serving_millis: Mapped[int | None] = mapped_column(Integer)
    course: Mapped[str | None] = mapped_column(String(20))

class CouponStock(Base):
    __tablename__ = "coupon_stock"
    code: Mapped[str] = mapped_column(String(30), primary_key=True)
    remaining: Mapped[int] = mapped_column(Integer)

class Promotion(Base):
    __tablename__ = "promotions"
    code: Mapped[str] = mapped_column(String(30), primary_key=True)
    min_subtotal_paise: Mapped[int] = mapped_column(Integer)
    fixed_discount_paise: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text, default="")

class Confirmation(Base):
    __tablename__ = "confirmations"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    cart_version: Mapped[int] = mapped_column(Integer)
    snapshot_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[int] = mapped_column(Integer)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False)
    high_value_approved: Mapped[bool] = mapped_column(Boolean, default=False)

class Order(Base):
    __tablename__ = "orders"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    confirmation_id: Mapped[str] = mapped_column(ForeignKey("confirmations.id"), unique=True)
    items: Mapped[list] = mapped_column(JSON)
    total_paise: Mapped[int] = mapped_column(Integer)
    city: Mapped[str] = mapped_column(String(100))
    address: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[int] = mapped_column(Integer, default=now)
    cancelled_at: Mapped[int | None] = mapped_column(Integer)

class CheckoutReceipt(Base):
    __tablename__ = "checkout_receipts"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"))

class PaymentAttempt(Base):
    __tablename__ = "payment_attempts"
    __table_args__ = (UniqueConstraint("user_id", "checkout_key"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    confirmation_id: Mapped[str] = mapped_column(ForeignKey("confirmations.id"), unique=True)
    checkout_key: Mapped[str | None] = mapped_column(String(128))
    card: Mapped[str] = mapped_column(String(16))
    amount_paise: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(24), default="PENDING")
    intent_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    charge_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    refund_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    order_id: Mapped[str | None] = mapped_column(ForeignKey("orders.id"), unique=True)
    reason: Mapped[str | None] = mapped_column(String(80))
    cancellation_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[int] = mapped_column(Integer, default=now)

class StripeWebhookEvent(Base):
    __tablename__ = "stripe_webhook_events"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    payment_id: Mapped[str] = mapped_column(ForeignKey("payment_attempts.id"))
    event_type: Mapped[str] = mapped_column(String(80))

class CartPolicy(Base):
    __tablename__ = "cart_policies"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    rules: Mapped[dict] = mapped_column(JSON, default=dict)
    coupon: Mapped[str | None] = mapped_column(String(30))

class ChatState(Base):
    __tablename__ = "chat_states"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    state: Mapped[dict] = mapped_column(JSON, default=dict)

class FoodPreference(Base):
    __tablename__ = "food_preferences"
    __table_args__ = (UniqueConstraint("user_id", "kind", "value"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    value: Mapped[str] = mapped_column(String(200))
    sentiment: Mapped[str] = mapped_column(String(10))
    updated_at: Mapped[int] = mapped_column(Integer, default=now)

class FoodPreferenceChunk(Base):
    __tablename__ = "food_preference_chunks"
    preference_id: Mapped[str] = mapped_column(ForeignKey("food_preferences.id", ondelete="CASCADE"), primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(150))
    vector: Mapped[list] = mapped_column(JSON)

class FoodMemoryAccess(Base):
    __tablename__ = "food_memory_access"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    team: Mapped[str] = mapped_column(String(100))
    expires_at: Mapped[int] = mapped_column(Integer)

class ScheduledOrder(Base):
    __tablename__ = "scheduled_orders"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    confirmation_id: Mapped[str] = mapped_column(ForeignKey("confirmations.id"), unique=True)
    snapshot: Mapped[dict] = mapped_column(JSON)
    due_at: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="SCHEDULED")
    order_id: Mapped[str | None] = mapped_column(ForeignKey("orders.id"))
    reason: Mapped[str | None] = mapped_column(Text)

class Feast(Base):
    __tablename__ = "feasts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(100))
    city: Mapped[str] = mapped_column(String(100))
    budget_paise: Mapped[int] = mapped_column(Integer)
    members: Mapped[dict] = mapped_column(JSON, default=dict)
    selections: Mapped[dict] = mapped_column(JSON, default=dict)

class FeastCart(Base):
    __tablename__ = "feast_carts"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    feast_id: Mapped[str] = mapped_column(ForeignKey("feasts.id"))
    snapshot: Mapped[dict] = mapped_column(JSON)

class Recovery(Base):
    __tablename__ = "recoveries"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"))
    reason: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(30), default="PROPOSED")
    replacement_order_id: Mapped[str | None] = mapped_column(ForeignKey("orders.id"))
    replacement_dish_id: Mapped[str | None] = mapped_column(String(100))
    prepared_cart_version: Mapped[int | None] = mapped_column(Integer)
