"""Sold-out flow. Every role may use it: staff mark wines from the floor."""

import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.db import get_db
from app.core.timeutil import today_local
from app.models import MenuListing, User, Wine
from app.schemas.wine import AvailableIn, SoldOutIn, SoldOutResult
from app.services.menu import set_sold_out, sold_out_timestamp

router = APIRouter(prefix="/listings", tags=["listings"])

MAX_DAYS_BACK = 31


def _on_menu(db: Session, ids: list[uuid.UUID]) -> list[MenuListing]:
    """The listings, locked, or 404 if any is not on this restaurant's menu (all or nothing)."""
    stmt = (
        select(MenuListing)
        .join(Wine, Wine.id == MenuListing.wine_id)
        .where(MenuListing.id.in_(ids), MenuListing.is_active, Wine.archived_at.is_(None))
        .order_by(MenuListing.id)
        .with_for_update(of=MenuListing)
    )
    found = list(db.scalars(stmt))
    if len(found) != len(set(ids)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="listing_not_found")
    return found


@router.post("/sold-out", response_model=SoldOutResult)
def mark_sold_out(
    body: SoldOutIn, db: Session = Depends(get_db), _user: User = Depends(current_user)
) -> SoldOutResult:
    today = today_local()
    day = body.sold_out_on
    if day and not today - timedelta(days=MAX_DAYS_BACK) <= day <= today:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="invalid_sold_out_date")
    changed = set_sold_out(_on_menu(db, body.listing_ids), sold_out_timestamp(day))
    db.commit()
    return SoldOutResult(changed_ids=changed)


@router.post("/available", response_model=SoldOutResult)
def mark_available(
    body: AvailableIn, db: Session = Depends(get_db), _user: User = Depends(current_user)
) -> SoldOutResult:
    changed = set_sold_out(_on_menu(db, body.listing_ids), None)
    db.commit()
    return SoldOutResult(changed_ids=changed)
