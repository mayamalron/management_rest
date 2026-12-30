import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.timeutil import today_local
from app.models import WineColor
from app.schemas.common import Price, optional_text, required_text


class ListingIn(BaseModel):
    section: required_text(100)
    bottle_price: Price
    glass_price: Price | None = None
    is_active: bool = True


class OnMenuIn(BaseModel):
    on_menu: bool


class ListingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    section: str
    bottle_price: Decimal
    glass_price: Decimal | None
    display_order: int
    is_active: bool
    sold_out: bool
    sold_out_at: datetime | None


class WineIn(BaseModel):
    """Full wine document (create and update). ``listing`` None leaves the menu listing as is."""

    producer: required_text(200)
    name: required_text(300)
    vintage: int | None = Field(default=None, ge=1800)
    color: WineColor
    country: optional_text(100) = None
    region: optional_text(200) = None
    grapes: optional_text(300) = None
    bottle_size_ml: int = Field(default=750, ge=50, le=30000)
    notes: optional_text(5000) = None
    listing: ListingIn | None = None

    @field_validator("vintage")
    @classmethod
    def _not_in_the_future(cls, v: int | None) -> int | None:
        if v is not None and v > today_local().year:
            raise ValueError("vintage is in the future")
        return v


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
    notes: str | None
    archived_at: datetime | None
    listing: ListingOut | None


class PriceHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    bottle_price: Decimal
    glass_price: Decimal | None
    changed_at: datetime


ListingIds = Annotated[list[uuid.UUID], Field(min_length=1, max_length=500)]


class SoldOutIn(BaseModel):
    listing_ids: ListingIds
    # The day the wines ran out (Israel time). None = now. Supports "yesterday's sold-out".
    sold_out_on: date | None = None


class AvailableIn(BaseModel):
    listing_ids: ListingIds


class SoldOutResult(BaseModel):
    # Only the listings this request actually changed, so the client can undo exactly those.
    changed_ids: list[uuid.UUID]
