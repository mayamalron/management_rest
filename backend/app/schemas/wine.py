import uuid
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.models import WineColor


class ListingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    section: str
    bottle_price: Decimal
    glass_price: Decimal | None
    is_active: bool
    sold_out: bool


class WineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    producer: str
    name: str
    vintage: int | None
    color: WineColor
    country: str | None
    region: str | None
    grapes: str | None
    bottle_size_ml: int
    listings: list[ListingOut]
