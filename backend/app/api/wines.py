"""Wines, each with its menu listing. Wines are archived rather than deleted."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, contains_eager

from app.api.deps import current_user, menu_editor
from app.core.db import get_db
from app.core.timeutil import utcnow
from app.models import MenuListing, MenuPriceHistory, User, Wine
from app.schemas.wine import ListingIn, OnMenuIn, PriceHistoryOut, WineIn, WineOut
from app.services.menu import save_listing
from app.services.wines import same_wine_exists

router = APIRouter(prefix="/wines", tags=["wines"])


def _get(db: Session, wine_id: uuid.UUID) -> Wine:
    wine = db.get(Wine, wine_id)  # scoped: another restaurant's wine is not found
    if wine is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="wine_not_found")
    return wine


def _reject_duplicate(db: Session, data: WineIn, wine_id: uuid.UUID | None = None) -> None:
    if same_wine_exists(db, data, wine_id):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="wine_exists")


@router.get("", response_model=list[WineOut])
def list_wines(db: Session = Depends(get_db), _user: User = Depends(current_user)) -> list[Wine]:
    """Current (not archived) wines, in menu order within each color."""
    stmt = (
        select(Wine)
        .outerjoin(Wine.listing)
        .options(contains_eager(Wine.listing))
        .where(Wine.archived_at.is_(None))
        .order_by(
            Wine.color, MenuListing.display_order.asc().nulls_last(), Wine.producer, Wine.name
        )
    )
    return list(db.scalars(stmt))


@router.get("/{wine_id}", response_model=WineOut)
def get_wine(
    wine_id: uuid.UUID, db: Session = Depends(get_db), _user: User = Depends(current_user)
) -> Wine:
    return _get(db, wine_id)


@router.post("", response_model=WineOut, status_code=status.HTTP_201_CREATED)
def create_wine(
    body: WineIn, db: Session = Depends(get_db), user: User = Depends(menu_editor)
) -> Wine:
    _reject_duplicate(db, body)
    wine = Wine(restaurant_id=user.restaurant_id, **body.model_dump(exclude={"listing"}))
    db.add(wine)
    db.flush()
    if body.listing:
        save_listing(db, wine, body.listing, user.id)
    db.commit()
    return wine


@router.put("/{wine_id}", response_model=WineOut)
def update_wine(
    wine_id: uuid.UUID,
    body: WineIn,
    db: Session = Depends(get_db),
    user: User = Depends(menu_editor),
) -> Wine:
    wine = _get(db, wine_id)
    _reject_duplicate(db, body, wine_id)
    for field, value in body.model_dump(exclude={"listing"}).items():
        setattr(wine, field, value)
    if body.listing:
        save_listing(db, wine, body.listing, user.id)
    db.commit()
    return wine


def _get_current(db: Session, wine_id: uuid.UUID) -> Wine:
    wine = _get(db, wine_id)
    if wine.archived_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="wine_not_found")
    return wine


@router.put("/{wine_id}/listing", response_model=WineOut)
def set_listing(
    wine_id: uuid.UUID,
    body: ListingIn,
    db: Session = Depends(get_db),
    user: User = Depends(menu_editor),
) -> Wine:
    """Section and prices, without touching the wine's own details."""
    wine = _get_current(db, wine_id)
    save_listing(db, wine, body, user.id)
    db.commit()
    return wine


@router.put("/{wine_id}/on-menu", response_model=WineOut)
def set_on_menu(
    wine_id: uuid.UUID,
    body: OnMenuIn,
    db: Session = Depends(get_db),
    _user: User = Depends(menu_editor),
) -> Wine:
    """Take the wine off the menu, or put it back in its old place at its old price."""
    wine = _get_current(db, wine_id)
    if wine.listing is not None:
        wine.listing.is_active = body.on_menu
        db.commit()
    elif body.on_menu:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="price_missing")
    return wine


@router.delete("/{wine_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_wine(
    wine_id: uuid.UUID, db: Session = Depends(get_db), _user: User = Depends(menu_editor)
) -> None:
    """Hide the wine everywhere but keep it and its history. Undo with /restore."""
    wine = _get(db, wine_id)
    if wine.archived_at is None:
        wine.archived_at = utcnow()
        db.commit()


@router.post("/{wine_id}/restore", response_model=WineOut)
def restore_wine(
    wine_id: uuid.UUID, db: Session = Depends(get_db), _user: User = Depends(menu_editor)
) -> Wine:
    wine = _get(db, wine_id)
    wine.archived_at = None
    db.commit()
    return wine


@router.get("/{wine_id}/price-history", response_model=list[PriceHistoryOut])
def price_history(
    wine_id: uuid.UUID, db: Session = Depends(get_db), _user: User = Depends(current_user)
) -> list[MenuPriceHistory]:
    """Menu prices of this wine, newest first."""
    _get(db, wine_id)
    stmt = (
        select(MenuPriceHistory)
        .join(MenuPriceHistory.listing)
        .where(MenuListing.wine_id == wine_id)
        .order_by(MenuPriceHistory.changed_at.desc())
    )
    return list(db.scalars(stmt))
