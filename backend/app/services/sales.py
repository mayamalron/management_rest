"""Recording sales and working out the sales and stock figures."""

import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from decimal import Decimal

from rapidfuzz import fuzz
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.timeutil import ISRAEL_TZ, today_local
from app.models import (
    PosItem,
    Sale,
    SaleBatch,
    ServingUnit,
    Wine,
)
from app.schemas.sales import Dashboard, ImportItem, WineFigures
from app.services import stock
from app.services.invoice_math import CENT, round_money
from app.services.invoices import latest_costs
from app.services.sales_file import SaleRow
from app.services.wine_matching import CLEAR_LEAD, MAYBE, SURE, normalize

ZERO = Decimal(0)
UNIT_WORDS = re.compile(r"\b(כוס|כוסות|בקבוק|בקבוקים|glass|bottle|btl|יין)\b")
GLASS = re.compile(r"\b(כוס|כוסות|glass)\b")
SUMMARY = re.compile(r"^(סהכ|total)\b")


# --- Matching POS items to wines -----------------------------------------------------------


def item_key(name: str) -> str:
    return normalize(name)[:300] or name[:300]


@dataclass(frozen=True)
class NameMatch:
    wine: Wine
    sure: bool


class WineNames:
    """Finds the current wine that a free-text name is about, by similarity."""

    def __init__(self, db: Session) -> None:
        self.wines = list(db.scalars(select(Wine).where(Wine.archived_at.is_(None))))
        self.names = [
            (normalize(f"{w.producer} {w.name} {w.vintage or ''}"), normalize(w.name))
            for w in self.wines
        ]

    def find(self, key: str) -> NameMatch | None:
        text = " ".join(UNIT_WORDS.sub(" ", key).split())
        if not text or SUMMARY.match(key):
            return None
        scores = sorted(
            (
                (max(fuzz.token_sort_ratio(text, n) for n in names) / 100, i)
                for i, names in enumerate(self.names)
            ),
            reverse=True,
        )
        if not scores or scores[0][0] < MAYBE:
            return None
        if len(scores) > 1 and scores[0][0] - scores[1][0] < CLEAR_LEAD:
            return None
        score, i = scores[0]
        return NameMatch(self.wines[i], score >= SURE)


def match_items(db: Session, rows: Sequence[SaleRow]) -> list[ImportItem]:
    """One entry per item name: what was chosen before, or else the wine with a similar name."""
    groups: dict[str, list[SaleRow]] = {}
    for row in rows:
        groups.setdefault(item_key(row.item), []).append(row)
    known = {p.key: p for p in db.scalars(select(PosItem))}
    names = WineNames(db)
    ids = {w.id for w in names.wines}
    items = []
    for key, group in groups.items():
        before = known.get(key)
        if before and before.wine_id is not None and before.wine_id not in ids:
            before = None  # the wine was archived
        found = None if before else names.find(key)
        totals = [r.total for r in group if r.total is not None]
        guess = ServingUnit.glass if GLASS.search(key) else ServingUnit.bottle
        items.append(
            ImportItem(
                key=key,
                name=group[0].item,
                quantity=sum((r.quantity for r in group), ZERO),
                total=sum(totals, ZERO) if totals else None,
                wine_id=before.wine_id if before else found.wine.id if found else None,
                unit=before.unit if before else guess,
                remembered=before is not None,
                sure=before is not None or bool(found and found.sure),
            )
        )
    return items


def remember_items(db: Session, restaurant_id: uuid.UUID, choices: dict) -> None:
    known = {p.key: p for p in db.scalars(select(PosItem).where(PosItem.key.in_(choices)))}
    for key, choice in choices.items():
        item = known.get(key)
        if item is None:
            item = PosItem(restaurant_id=restaurant_id, key=key)
            db.add(item)
        item.wine_id, item.unit = choice.wine_id, choice.unit


# --- Recording -----------------------------------------------------------------------------


def menu_price(wine: Wine, unit: ServingUnit) -> Decimal | None:
    if wine.listing is None:
        return None
    return wine.listing.bottle_price if unit == ServingUnit.bottle else wine.listing.glass_price


def new_sale(
    batch: SaleBatch,
    wine: Wine,
    unit: ServingUnit,
    quantity: Decimal,
    sold_at: datetime,
    unit_price: Decimal | None,
    total: Decimal | None = None,
) -> Sale:
    if unit_price is None:
        unit_price = menu_price(wine, unit)
    if total is None and unit_price is not None:
        total = round_money(unit_price * quantity)
    return Sale(
        id=uuid.uuid4(),
        restaurant_id=batch.restaurant_id,
        batch_id=batch.id,
        wine_id=wine.id,
        unit=unit,
        quantity=quantity,
        unit_price=unit_price,
        total=total,
        sold_at=sold_at,
        source=batch.source,
    )


def record(
    db: Session, batch: SaleBatch, sales: Sequence[Sale], wines: dict[uuid.UUID, Wine]
) -> None:
    """The caller locked the wines."""
    db.add(batch)
    db.flush()
    db.add_all(sales)
    db.flush()
    stock.take_sold(db, sales, wines)


# --- Figures -------------------------------------------------------------------------------


def _day(at: datetime):
    return at.astimezone(ISRAEL_TZ).date()


def dashboard(db: Session, days: int) -> Dashboard:
    today = today_local()
    start = today - timedelta(days=days - 1)
    first = db.scalar(select(func.min(Sale.sold_at)))
    data_from = _day(first) if first and _day(first) > start else None
    since = datetime.combine(start, time.min, ISRAEL_TZ)
    covered_days = (today - (data_from or start)).days + 1

    sold: dict[tuple, tuple[Decimal, Decimal]] = {
        (wine_id, unit): (quantity, total or ZERO)
        for wine_id, unit, quantity, total in db.execute(
            select(Sale.wine_id, Sale.unit, func.sum(Sale.quantity), func.sum(Sale.total))
            .where(Sale.sold_at >= since)
            .group_by(Sale.wine_id, Sale.unit)
        )
    }
    last_sold = {
        wine_id: at
        for wine_id, at in db.execute(
            select(Sale.wine_id, func.max(Sale.sold_at)).group_by(Sale.wine_id)
        )
    }
    levels, known, costs = stock.stock_levels(db), stock.baselines(db), latest_costs(db)

    figures = []
    uncounted = 0
    # Archived wines too: they may have been sold in the period.
    for w in db.scalars(select(Wine).options(joinedload(Wine.listing))):
        bottles, bottle_total = sold.get((w.id, ServingUnit.bottle), (ZERO, ZERO))
        glasses, glass_total = sold.get((w.id, ServingUnit.glass), (ZERO, ZERO))
        if w.archived_at and not bottles and not glasses:
            continue
        base = known.get(w.id)
        level = levels.get(w.id, ZERO) if base and not w.archived_at else None
        cost = costs.get(w.id)
        listed = w.listing is not None and w.listing.is_active and not w.archived_at
        uncounted += listed and level is None

        pace = bottles + stock.in_bottles(glasses, ServingUnit.glass, w)
        # A wine that first arrived within the period hasn't had the time to sell.
        arrived = base.first_received if base else None
        is_new = bool(arrived and arrived >= since and w.created_at >= arrived - timedelta(days=1))
        on_offer = listed or bool(level and level > 0)
        value = round_money(max(level, ZERO) * cost) if level is not None and cost else None
        figures.append(
            WineFigures(
                wine_id=w.id,
                name=" ".join(str(x) for x in (w.producer, w.name, w.vintage) if x),
                bottles=bottles,
                glasses=glasses,
                revenue=bottle_total + glass_total,
                last_sold_on=_day(last_sold[w.id]) if w.id in last_sold else None,
                slow=first is not None and pace <= 0 and on_offer and not is_new,
                stock=level,
                counted_on=_day(base.last_count) if base and base.last_count else None,
                days_left=int(max(level, ZERO) * covered_days / pace)
                if level is not None and pace > 0
                else None,
                unit_cost=cost,
                stock_value=value,
            )
        )
    return Dashboard(
        days=days,
        data_from=data_from,
        revenue=sum((f.revenue for f in figures), ZERO).quantize(CENT),
        bottles=sum((f.bottles for f in figures), ZERO),
        glasses=sum((f.glasses for f in figures), ZERO),
        stock_bottles=sum((max(f.stock, ZERO) for f in figures if f.stock is not None), ZERO),
        stock_value=sum((f.stock_value for f in figures if f.stock_value), ZERO).quantize(CENT),
        without_cost=sum(1 for f in figures if f.stock and f.stock > 0 and not f.unit_cost),
        uncounted=uncounted,
        wines=figures,
    )
