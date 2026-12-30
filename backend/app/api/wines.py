"""Wines, each with its menu listing. Wines are archived rather than deleted."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, contains_eager

from app.api.deps import current_user, menu_editor
from app.core.db import get_db
from app.core.timeutil import utcnow
from app.models import MenuListing, MenuPriceHistory, User, Wine
from app.schemas.wine import PriceHistoryOut, WineIn, WineOut
from app.services.menu import save_listing

router = APIRouter(prefix="/wines", tags=["wines"])


def _get(db: Session, wine_id: uuid.UUID) -> Wine:
    wine = db.get(Wine, wine_id)  # scoped: another restaurant's wine is not found
    if wine is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="wine_not_found")
    return wine


def _reject_duplicate(db: Session, data: WineIn, wine_id: uuid.UUID | None = None) -> None:
    stmt = select(Wine.id).where(
        func.lower(Wine.producer) == data.producer.lower(),
        func.lower(Wine.name) == data.name.lower(),
        Wine.vintage.is_not_distinct_from(data.vintage),
        Wine.bottle_size_ml == data.bottle_size_ml,
        Wine.archived_at.is_(None),
    )
    if wine_id is not None:
        stmt = stmt.where(Wine.id != wine_id)
    if db.scalar(stmt.limit(1)) is not None:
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
