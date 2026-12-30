"""Reads a CSV of other restaurants' prices, using the same table reader as the sales import."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timeutil import today_local
from app.models import CompetitorPrice, ServingUnit
from app.schemas.pricing import CompetitorImportOptions, CompetitorItem
from app.services.invoice_math import parse_number, round_money
from app.services.sales import GLASS, WineNames, item_key
from app.services.sales_file import Table, match_header, parse_date

HEADER_WORDS = {
    "competitor": ("מסעדה", "מתחר", "מקום", "restaurant", "competitor", "venue"),
    "wine": ("שם היין", "יין", "פריט", "מוצר", "wine", "item", "name", "שם"),
    "price": ("מחיר", "price"),
    "unit": ("יחידה", "כוס", "סוג", "unit", "glass", "size"),
    "date": ("תאריך", "date"),
    "source": ("מקור", "קישור", "הערות", "source", "url", "link", "notes"),
}


@dataclass(frozen=True)
class CompetitorRow:
    competitor: str
    wine: str
    price: Decimal
    unit: ServingUnit
    observed_on: date
    source: str | None


def suggest_mapping(header: list[str]) -> dict[str, int | None]:
    return match_header(header, HEADER_WORDS)


def read_rows(
    table: Table, options: CompetitorImportOptions
) -> tuple[list[CompetitorRow], list[tuple[int, str]]]:
    """The prices, and (line, problem) for rows that can't be used."""
    m = options.mapping
    rows, problems = [], []
    for line, cells in table.rows:

        def cell(index: int | None, cells: list[str] = cells) -> str:
            text = cells[index] if index is not None and index < len(cells) else ""
            return text.replace("\x00", "")

        wine = cell(m.wine)[:300]
        if not wine:
            continue
        competitor = cell(m.competitor)[:200] or options.competitor_name
        if not competitor:
            problems.append((line, "no_competitor"))
            continue
        price = parse_number(cell(m.price))
        if price is None or not 0 < price < 1_000_000:
            problems.append((line, "bad_price"))
            continue
        observed = options.observed_on or today_local()
        if m.date is not None and cell(m.date):
            at = parse_date(cell(m.date))
            if at is None or at.date() > today_local() or at.year < 2000:
                problems.append((line, "bad_date"))
                continue
            observed = at.date()
        is_glass = GLASS.search(item_key(cell(m.unit))) or GLASS.search(item_key(wine))
        rows.append(
            CompetitorRow(
                competitor=competitor,
                wine=wine,
                price=round_money(price),
                unit=ServingUnit.glass if is_glass else ServingUnit.bottle,
                observed_on=observed,
                source=cell(m.source)[:1000] or None,
            )
        )
    return rows, problems


def match_items(db: Session, rows: Sequence[CompetitorRow]) -> list[CompetitorItem]:
    """One entry per wine name, with the wine on our list that has a similar name."""
    groups: dict[str, list[CompetitorRow]] = {}
    for row in rows:
        groups.setdefault(item_key(row.wine), []).append(row)
    names = WineNames(db)
    items = []
    for key, group in groups.items():
        found = names.find(key)
        items.append(
            CompetitorItem(
                key=key,
                name=group[0].wine,
                count=len(group),
                wine_id=found.wine.id if found else None,
                sure=bool(found and found.sure),
            )
        )
    return items


def _same(competitor: str, wine_id: uuid.UUID | None, wine: str | None, *rest: object) -> tuple:
    return (item_key(competitor), wine_id or item_key(wine or ""), *rest)


def add_rows(
    db: Session,
    restaurant_id: uuid.UUID,
    rows: Sequence[CompetitorRow],
    choices: dict[str, uuid.UUID | None],
) -> tuple[int, int]:
    """Adds the prices that aren't there yet, so a file can be imported again. (added, known)"""
    known = set()
    for p in db.scalars(select(CompetitorPrice)):
        rest = (p.price, p.unit, p.observed_on)
        known.add(_same(p.competitor_name, p.wine_id, None, *rest) if p.wine_id else None)
        known.add(_same(p.competitor_name, None, p.wine_text, *rest))
    added = 0
    for r in rows:
        wine_id = choices[item_key(r.wine)]
        rest = (r.price, r.unit, r.observed_on)
        same = {_same(r.competitor, None, r.wine, *rest)}
        if wine_id:
            same.add(_same(r.competitor, wine_id, None, *rest))
        if same & known:
            continue
        known |= same
        db.add(
            CompetitorPrice(
                restaurant_id=restaurant_id,
                competitor_name=r.competitor,
                wine_id=wine_id,
                wine_text=r.wine,
                price=r.price,
                unit=r.unit,
                observed_on=r.observed_on,
                source=r.source,
            )
        )
        added += 1
    return added, len(rows) - added
