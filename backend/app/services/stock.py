"""Stock ledger rules. Everything that changes stock because of sales or counts is here."""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.timeutil import utcnow
from app.models import MovementType, Sale, SaleBatch, ServingUnit, StockMovement, Wine

COUNT_REFERENCE = "ספירת מלאי"


@dataclass(frozen=True)
class Baseline:
    """Since when a wine's stock is known. Without a delivery or a count it isn't."""

    first: datetime  # first delivery or count
    first_received: datetime | None
    last_count: datetime | None


def lock_wines(db: Session, wine_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Wine]:
    """The current wines with these ids, locked so stock changes happen one at a time."""
    stmt = (
        select(Wine)
        .where(Wine.id.in_(set(wine_ids)), Wine.archived_at.is_(None))
        .order_by(Wine.id)
        .with_for_update()
    )
    return {w.id: w for w in db.scalars(stmt)}


def stock_levels(db: Session, wine_ids: Iterable[uuid.UUID] | None = None) -> dict:
    stmt = select(StockMovement.wine_id, func.sum(StockMovement.quantity_delta)).group_by(
        StockMovement.wine_id
    )
    if wine_ids is not None:
        stmt = stmt.where(StockMovement.wine_id.in_(set(wine_ids)))
    return {wine_id: total for wine_id, total in db.execute(stmt)}


def baselines(
    db: Session, wine_ids: Iterable[uuid.UUID] | None = None
) -> dict[uuid.UUID, Baseline]:
    kind = StockMovement.movement_type
    received = func.min(StockMovement.moved_at).filter(kind == MovementType.received)
    counted = func.max(StockMovement.moved_at).filter(kind == MovementType.adjustment)
    stmt = (
        select(StockMovement.wine_id, func.min(StockMovement.moved_at), received, counted)
        .where(kind.in_([MovementType.received, MovementType.adjustment]))
        .group_by(StockMovement.wine_id)
    )
    if wine_ids is not None:
        stmt = stmt.where(StockMovement.wine_id.in_(set(wine_ids)))
    return {wine_id: Baseline(*rest) for wine_id, *rest in db.execute(stmt)}


def in_bottles(quantity: Decimal, unit: ServingUnit, wine: Wine) -> Decimal:
    if unit == ServingUnit.bottle:
        return quantity
    glasses = get_settings().glasses_per_bottle * wine.bottle_size_ml / 750
    return (quantity / glasses).quantize(Decimal("0.001"))


def take_sold(db: Session, sales: Sequence[Sale], wines: dict[uuid.UUID, Wine]) -> None:
    """Take sales out of stock, unless the stock already reflects them.

    A sale from before the latest count was already gone when the bottles were counted, and one
    from before the first delivery or count came out of bottles that were never recorded.
    """
    known = baselines(db, wines)
    for sale in sales:
        base = known.get(sale.wine_id)
        if base is None or sale.sold_at < max(base.first, base.last_count or base.first):
            continue
        db.add(
            StockMovement(
                restaurant_id=sale.restaurant_id,
                wine_id=sale.wine_id,
                quantity_delta=-in_bottles(sale.quantity, sale.unit, wines[sale.wine_id]),
                movement_type=MovementType.sold,
                moved_at=sale.sold_at,
                sale_id=sale.id,
            )
        )


def return_sold(db: Session, batch: SaleBatch) -> None:
    """Before deleting a batch: put its bottles back, except where a later count settled it."""
    movements = list(
        db.scalars(
            select(StockMovement)
            .join(Sale, Sale.id == StockMovement.sale_id)
            .where(Sale.batch_id == batch.id)
        )
    )
    known = baselines(db, {m.wine_id for m in movements})
    for m in movements:
        base = known.get(m.wine_id)
        if base and base.last_count and base.last_count > batch.recorded_at:
            continue
        db.add(
            StockMovement(
                restaurant_id=m.restaurant_id,
                wine_id=m.wine_id,
                quantity_delta=-m.quantity_delta,
                movement_type=MovementType.sold,
                moved_at=m.moved_at,
                reference="ביטול מכירה",
            )
        )


def count(db: Session, wine: Wine, bottles: Decimal, current: Decimal) -> None:
    db.add(
        StockMovement(
            restaurant_id=wine.restaurant_id,
            wine_id=wine.id,
            quantity_delta=bottles - current,
            movement_type=MovementType.adjustment,
            moved_at=utcnow(),
            reference=COUNT_REFERENCE,
        )
    )
