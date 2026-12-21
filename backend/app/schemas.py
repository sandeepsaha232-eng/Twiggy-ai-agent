from typing import Literal
from pydantic import BaseModel, Field, ConfigDict, model_validator

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]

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

class AddItem(Input):
    dish_id: str = Field(min_length=1, max_length=100)
    quantity: int = Field(default=1, ge=1, le=99)

class SetQuantity(Input):
    quantity: int = Field(ge=0, le=99)

class PlaceOrder(Input):
    confirmation_id: str = Field(min_length=1, max_length=128)

class HighValueApproval(PlaceOrder):
    approved: Literal[True]

class CartRules(Input):
    diet: Diet | None = None
    allergens: list[str] = Field(default_factory=list, max_length=50)
    max_total: float | None = Field(default=None, gt=0, le=100000)
    max_eta: int | None = Field(default=None, ge=1, le=300)

class Coupon(Input):
    code: str | None = Field(default=None,max_length=30)

class ScheduleOrder(PlaceOrder):
    due_at: int

class FeastCreate(Input):
    title: str = Field(min_length=1,max_length=100)
    budget: float = Field(gt=0,le=100000)

class GuardianReport(Input):
    reason: Literal["delayed","unavailable","wrong_item","cancelled"]

class GuardianAccept(Input):
    dish_id: str = Field(min_length=1,max_length=100)

class ChatInput(Input):
    message: str = Field(min_length=1,max_length=3000)
