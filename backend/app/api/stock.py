"""Stock counts, breakage and the movements of a wine."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user, menu_editor
from app.core.db import get_db
from app.core.timeutil import ISRAEL_TZ, utcnow
from app.models import MovementType, StockMovement, User
from app.schemas.sales import BreakageIn, CountIn, MovementOut, StockOut
from app.services import stock

router = APIRouter(prefix="/stock", tags=["stock"])


@router.get("", response_model=list[StockOut])
def list_stock(
    db: Session = Depends(get_db), _user: User = Depends(current_user)
) -> list[StockOut]:
    """Bottles of every wine whose stock is known. Staff may see this, but not costs or sales."""
    levels = stock.stock_levels(db)
    return [
        StockOut(
            wine_id=wine_id,
            bottles=levels[wine_id],
            counted_on=base.last_count and base.last_count.astimezone(ISRAEL_TZ).date(),
        )
        for wine_id, base in stock.baselines(db).items()
    ]


@router.post("/count", status_code=status.HTTP_204_NO_CONTENT)
def count_stock(
    body: CountIn, db: Session = Depends(get_db), _user: User = Depends(menu_editor)
) -> None:
    """Set the stock to what was counted."""
    counted = {line.wine_id: line.bottles for line in body.lines}
    wines = stock.lock_wines(db, counted)
    if len(wines) != len(counted):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="wine_not_found")
    levels = stock.stock_levels(db, counted)
    for wine_id, bottles in counted.items():
        stock.count(db, wines[wine_id], bottles, levels.get(wine_id, 0))
    db.commit()


@router.post("/breakage", status_code=status.HTTP_204_NO_CONTENT)
def record_breakage(
    body: BreakageIn, db: Session = Depends(get_db), _user: User = Depends(menu_editor)
) -> None:
    """Bottles that broke, were corked or are otherwise gone without being sold."""
    wine = stock.lock_wines(db, [body.wine_id]).get(body.wine_id)
    if wine is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="wine_not_found")
    if wine.id not in stock.baselines(db, [wine.id]):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="stock_unknown")
    db.add(
        StockMovement(
            restaurant_id=wine.restaurant_id,
            wine_id=wine.id,
            quantity_delta=-body.bottles,
            movement_type=MovementType.breakage,
            moved_at=utcnow(),
            reference=body.note,
        )
    )
    db.commit()


@router.get("/{wine_id}/movements", response_model=list[MovementOut])
def movements(
    wine_id: uuid.UUID, db: Session = Depends(get_db), _user: User = Depends(menu_editor)
) -> list:
    stmt = (
        select(StockMovement)
        .where(StockMovement.wine_id == wine_id)
        .order_by(StockMovement.moved_at.desc(), StockMovement.created_at.desc())
        .limit(20)
    )
    return list(db.scalars(stmt))
