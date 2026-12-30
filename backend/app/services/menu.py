"""Menu listing rules: placement, price history and the sold-out flag."""

import uuid
from collections.abc import Sequence
from datetime import date, datetime, time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.timeutil import ISRAEL_TZ, today_local, utcnow
from app.models import MenuListing, MenuPriceHistory, Wine
from app.schemas.wine import ListingIn


def record_price(db: Session, listing: MenuListing, changed_by_id: uuid.UUID | None = None) -> None:
    db.add(
        MenuPriceHistory(
            restaurant_id=listing.restaurant_id,
            listing_id=listing.id,
            bottle_price=listing.bottle_price,
            glass_price=listing.glass_price,
            changed_at=utcnow(),
            changed_by_id=changed_by_id,
        )
    )


def _end_of_section(db: Session, section: str) -> int:
    last = db.scalar(
        select(func.max(MenuListing.display_order)).where(MenuListing.section == section)
    )
    return (last or 0) + 10


def save_listing(db: Session, wine: Wine, data: ListingIn, user_id: uuid.UUID) -> None:
    """Create or update the wine's listing, and record the price if it is new or changed."""
    listing = wine.listing
    if listing is None:
        listing = MenuListing(
            restaurant_id=wine.restaurant_id,
            display_order=_end_of_section(db, data.section),
            **data.model_dump(),
        )
        wine.listing = listing
        db.flush()
        record_price(db, listing, user_id)
        return

    price_changed = (listing.bottle_price, listing.glass_price) != (
        data.bottle_price,
        data.glass_price,
    )
    if listing.section != data.section:
        listing.display_order = _end_of_section(db, data.section)
    for field, value in data.model_dump().items():
        setattr(listing, field, value)
    if price_changed:
        record_price(db, listing, user_id)


def sold_out_timestamp(day: date | None) -> datetime:
    """Now for today; the end of the day (Israel time) for a past day."""
    if day is None or day == today_local():
        return utcnow()
    return datetime.combine(day, time(23, 59), tzinfo=ISRAEL_TZ)


def set_sold_out(listings: Sequence[MenuListing], sold_out_at: datetime | None) -> list[uuid.UUID]:
    """Mark as sold out, or available when ``sold_out_at`` is None. Returns the changed ids."""
    sold_out = sold_out_at is not None
    changed = [m for m in listings if m.sold_out != sold_out]
    for m in changed:
        m.sold_out = sold_out
        m.sold_out_at = sold_out_at
    return [m.id for m in changed]
