from typing import Annotated, Literal
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator

Diet = Literal["veg", "jain", "eggetarian", "nonveg", "vegan"]

class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)

class Profile(Input):
    diet: Diet
    allergens: list[str] = Field(default_factory=list, max_length=50)
    city: str = Field(min_length=1, max_length=100)
    budget: float = Field(default=500, gt=0, le=100000)
    address: str = Field(default="", max_length=500)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def coordinates(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Provide both latitude and longitude")
        return self

class Signup(Profile):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$", max_length=254)
    password: str = Field(min_length=8, max_length=128)

class Login(Input):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)

class BudgetUpdate(Input):
    budget: float = Field(ge=0.01, le=100000)

class AddItem(Input):
    dish_id: str = Field(min_length=1, max_length=100)
    quantity: int = Field(default=1, ge=1, le=99)

class SetQuantity(Input):
    quantity: int = Field(ge=0, le=99)
    expected_version: int | None = Field(default=None, ge=0)

IdempotencyKey = Annotated[str, Field(min_length=1, max_length=128)]

class PlaceOrder(Input):
    confirmation_id: str = Field(min_length=1, max_length=128)

class SavedAddressInput(Input):
    address: str = Field(min_length=1,max_length=500)

class CheckoutEdits(Input):
    cart_version: int = Field(ge=0)
    additions: list[AddItem] = Field(default_factory=list, max_length=20)
    removals: list[AddItem] = Field(default_factory=list, max_length=20)
    coupon_rank: int | None = Field(default=None, ge=1, le=20)
    address_label: str | None = Field(default=None, min_length=1, max_length=50)
    diet: Diet | None = None

class HighValueApproval(PlaceOrder):
    approved: Literal[True]

class TestPaymentCheckout(HighValueApproval):
    card: Literal["success", "decline"] = "success"

    @field_validator("approved", mode="before")
    @classmethod
    def explicit_boolean(cls, value):
        if value is not True:
            raise ValueError("Explicit approval must be true")
        return value

class CartRules(Input):
    diet: Diet | None = None
    allergens: list[str] = Field(default_factory=list, max_length=50)
    max_total: float | None = Field(default=None, gt=0, le=100000)
    max_eta: int | None = Field(default=None, ge=1, le=300)
    exclude_ingredients: list[str] = Field(default_factory=list, max_length=30)

class MealPlan(Input):
    objective: Literal["protein", "exact", "closest", "rating", "cover", "variety", "courses", "protein_calories"]
    budget: float = Field(default=100000, gt=0, le=100000)
    min_dishes: int = Field(default=1, ge=1, le=30)
    max_dishes: int = Field(default=30, ge=1, le=30)
    servings: int | None = Field(default=None, ge=1, le=100)
    min_protein_g: int | None = Field(default=None, ge=1, le=1000)
    calories_below: int | None = Field(default=None, ge=1, le=100000)

    @model_validator(mode="after")
    def dish_counts(self):
        if self.min_dishes > self.max_dishes:
            raise ValueError("Minimum dish count exceeds maximum")
        if self.objective == "rating" and self.min_dishes != self.max_dishes:
            raise ValueError("Rating optimization requires a fixed dish count")
        if self.objective == "cover" and self.servings is None:
            raise ValueError("Covering requires a serving target")
        if self.objective == "protein_calories" and (self.min_protein_g is None or self.calories_below is None):
            raise ValueError("Nutrition optimization requires both protein and calorie limits")
        return self

class MealRanking(Input):
    objective: Literal["top_restaurant", "fastest_shortlist", "unique_vegetarian",
                       "best_within_margin", "cheaper_than_eta_benchmark"]
    max_eta: int | None = Field(default=None, ge=1, le=300)
    shortlist: int = Field(default=5, ge=1, le=120)
    rank: int = Field(default=2, ge=1, le=120)
    price_margin: float = Field(default=20, ge=0, le=100000)
    benchmark_rating: float = Field(default=4, ge=0, le=5)

class GroupNutritionPlan(Input):
    people: int = Field(ge=1, le=30)
    budget: float = Field(gt=0, le=100000)
    items: int = Field(ge=1, le=30)
    min_unique: int = Field(ge=1, le=30)
    max_per_dish: int = Field(ge=1, le=20)
    min_high_protein: int = Field(default=0, ge=0, le=30)
    high_protein_g: int = Field(default=20, ge=1, le=1000)
    min_vegetarian: int = Field(default=0, ge=0, le=30)
    min_vegan: int = Field(default=0, ge=0, le=30)
    desserts: int = Field(default=0, ge=0, le=30)
    max_eta: int = Field(ge=1, le=300)
    allergens: list[str] = Field(default_factory=list, max_length=50)

class DinerGroup(Input):
    people: int = Field(ge=1, le=20)
    diet: Diet = "nonveg"
    allergens: list[str] = Field(default_factory=list, max_length=50)

class DistinctMainsPlan(Input):
    groups: list[DinerGroup] = Field(min_length=1, max_length=20)
    budget: float = Field(gt=0, le=100000)
    max_eta: int = Field(ge=1, le=300)

    @model_validator(mode="after")
    def diner_limit(self):
        if sum(group.people for group in self.groups) > 20:
            raise ValueError("At most 20 diners can be allocated in this planner")
        return self

class Coupon(Input):
    code: str | None = Field(default=None,max_length=30)

class ScheduleOrder(PlaceOrder):
    due_at: int | None = None
    delivery_local: datetime | None = None
    timezone: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def schedule_time(self):
        if self.due_at is not None:
            if self.delivery_local is not None or self.timezone is not None:
                raise ValueError("Provide either a dispatch timestamp or a local delivery date and timezone")
        elif self.delivery_local is None or self.timezone is None or self.delivery_local.tzinfo is not None:
            raise ValueError("Provide a local delivery date without an offset and its IANA timezone")
        return self

class FeastCreate(Input):
    title: str = Field(min_length=1,max_length=100)
    budget: float = Field(gt=0,le=100000)

class GuardianReport(Input):
    reason: Literal["delayed","unavailable","wrong_item","cancelled"]

class GuardianAccept(Input):
    dish_id: str = Field(min_length=1,max_length=100)

class ChatInput(Input):
    message: str = Field(min_length=1,max_length=3000)


class FoodFeedback(Input):
    kind: Literal["dish", "cuisine"]
    value: str = Field(min_length=1, max_length=200)
    sentiment: Literal["like", "dislike"]


class FoodMemoryAccessRequest(Input):
    team: str = Field(min_length=1, max_length=100)
    days: int = Field(default=7, ge=1, le=30)
