"""Cost against price against other restaurants, for each wine, and the prices worth considering."""

import json
import re
import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.ai import errors as ai_errors
from app.ai.errors import AIError
from app.ai.schemas import PriceAdvice
from app.core.config import get_settings
from app.core.timeutil import today_local
from app.models import (
    CompetitorPrice,
    MenuListing,
    MenuPriceHistory,
    PriceRounding,
    PriceSuggestion,
    PricingSettings,
    ServingUnit,
    Wine,
    WineCost,
)
from app.schemas.pricing import (
    CostOut,
    PriceOption,
    PricingOverview,
    PricingSettingsIO,
    SuggestionOut,
    UnitDetails,
    UnitFigures,
    WinePricing,
    WinePricingDetails,
)
from app.services import pricing_math as calc
from app.services.invoice_math import round_money
from app.services.sales import dashboard

COMPETITOR_DAYS = 365  # older prices say little about today
SHOWN_ORDER = ["keep", "target", "middle", "market"]
SMALL_RISE = Decimal("1.01")  # a cost up by less than 1% isn't worth a flag


def get_pricing_settings(db: Session) -> PricingSettingsIO:
    saved = db.scalar(select(PricingSettings))
    if saved:
        return PricingSettingsIO.model_validate(saved)
    return PricingSettingsIO(
        target_margin_percent=Decimal(60),
        competitor_gap_percent=20,
        rounding=PriceRounding.nearest_5,
    )


def _menu_price(listing: MenuListing | MenuPriceHistory, unit: ServingUnit) -> Decimal | None:
    return listing.bottle_price if unit == ServingUnit.bottle else listing.glass_price


def _price_set_at(history: Sequence[MenuPriceHistory], unit: ServingUnit) -> datetime | None:
    """When the current price of this unit was set; a change of the other unit doesn't count."""
    since, last = None, None
    for row in history:  # oldest first
        price = _menu_price(row, unit)
        if since is None or price != last:
            since, last = row.changed_at, price
    return since


def _current(costs: Sequence[WineCost]) -> WineCost | None:
    return max(costs, key=lambda c: (c.cost_date, c.created_at), default=None)


def _figures(
    unit: ServingUnit,
    wine: Wine,
    costs: Sequence[WineCost],
    history: Sequence[MenuPriceHistory],
    competitors: Sequence[Decimal],
    settings: PricingSettingsIO,
) -> UnitFigures:
    price = _menu_price(wine.listing, unit) if wine.listing else None
    latest = _current(costs)
    cost = calc.cost_of(unit, latest.unit_cost, wine.bottle_size_ml) if latest else None
    middle = round_money(median(competitors)) if competitors else None
    result = UnitFigures(
        price=price,
        cost=cost,
        markup=None,
        margin_percent=None,
        cost_when_priced=None,
        competitor_median=middle,
        competitor_count=len(competitors),
        competitor_gap_percent=None,
        flags=[],
    )
    if not price:
        return result
    if cost is not None:
        result.markup = calc.markup_shown(price, cost)
        result.margin_percent = calc.margin_shown(price, cost)
        if calc.margin(price, cost) < settings.target_margin_percent:
            result.flags.append("low_margin")
        since = _price_set_at(history, unit)
        before = _current([c for c in costs if since and c.created_at <= since])
        if before:
            result.cost_when_priced = calc.cost_of(unit, before.unit_cost, wine.bottle_size_ml)
            if latest.unit_cost > before.unit_cost * SMALL_RISE:
                result.flags.append("cost_up")
    if middle:
        gap = (price - middle) / middle * 100
        result.competitor_gap_percent = gap.quantize(calc.TENTH)
        if abs(gap) > settings.competitor_gap_percent:
            result.flags.append("above_market" if gap > 0 else "below_market")
    return result


def _competitor_prices(db: Session, wine_ids: Sequence[uuid.UUID]) -> dict[tuple, list[Decimal]]:
    """Per wine and unit, the latest price of each restaurant."""
    rows = db.scalars(
        select(CompetitorPrice)
        .where(
            CompetitorPrice.wine_id.in_(wine_ids),
            CompetitorPrice.observed_on >= today_local() - timedelta(days=COMPETITOR_DAYS),
        )
        .order_by(CompetitorPrice.observed_on, CompetitorPrice.created_at)
    )
    latest: dict[tuple, dict[str, Decimal]] = defaultdict(dict)
    for row in rows:
        name = " ".join(row.competitor_name.casefold().split())
        latest[row.wine_id, row.unit][name] = row.price
    return {key: list(by_name.values()) for key, by_name in latest.items()}


def wine_figures(
    db: Session, settings: PricingSettingsIO, wine_id: uuid.UUID | None = None
) -> list[WinePricing]:
    """Of all current wines, or of one."""
    stmt = select(Wine).options(joinedload(Wine.listing)).where(Wine.archived_at.is_(None))
    if wine_id:
        stmt = stmt.where(Wine.id == wine_id)
    wines = list(db.scalars(stmt))
    ids = [w.id for w in wines]
    costs: dict[uuid.UUID, list[WineCost]] = defaultdict(list)
    for cost in db.scalars(select(WineCost).where(WineCost.wine_id.in_(ids))):
        costs[cost.wine_id].append(cost)
    history: dict[uuid.UUID, list[MenuPriceHistory]] = defaultdict(list)
    for row in db.scalars(
        select(MenuPriceHistory)
        .join(MenuPriceHistory.listing)
        .where(MenuListing.wine_id.in_(ids))
        .order_by(MenuPriceHistory.changed_at)
    ):
        history[row.listing_id].append(row)
    competitors = _competitor_prices(db, ids)

    result = []
    for w in wines:
        latest = _current(costs[w.id])
        units = {
            unit.value: _figures(
                unit,
                w,
                costs[w.id],
                history[w.listing.id] if w.listing else [],
                competitors.get((w.id, unit), []),
                settings,
            )
            for unit in ServingUnit
        }
        result.append(
            WinePricing(
                wine_id=w.id,
                unit_cost=latest.unit_cost if latest else None,
                cost_date=latest.cost_date if latest else None,
                **units,
            )
        )
    return result


def overview(db: Session) -> PricingOverview:
    settings, env = get_pricing_settings(db), get_settings()
    return PricingOverview(
        settings=settings,
        vat_percent=env.default_vat_percent,
        glasses_per_bottle=env.glasses_per_bottle,
        wines=wine_figures(db, settings),
    )


# --- Prices to consider ----------------------------------------------------------------------


def price_options(figures: UnitFigures, settings: PricingSettingsIO) -> list[PriceOption]:
    """The current price and computed ones. The AI may only choose among these."""
    prices: list[tuple[str, Decimal]] = []
    target = market = None
    if figures.price:
        prices.append(("keep", figures.price))
    if figures.cost:
        exact = calc.price_for_margin(figures.cost, settings.target_margin_percent)
        target = calc.menu_round(exact, settings.rounding, up=True)
        prices.append(("target", target))
    if figures.competitor_median:
        market = calc.menu_round(figures.competitor_median, settings.rounding)
        prices.append(("market", market))
    if target and market:
        prices.append(("middle", calc.menu_round((target + market) / 2, settings.rounding)))
    options, seen = [], set()
    for kind, price in prices:
        if price in seen:
            continue
        seen.add(price)
        known = figures.cost is not None
        options.append(
            PriceOption(
                kind=kind,
                price=price,
                markup=calc.markup_shown(price, figures.cost) if known else None,
                margin_percent=calc.margin_shown(price, figures.cost) if known else None,
            )
        )
    return sorted(options, key=lambda o: SHOWN_ORDER.index(o.kind))


def _suggestion(
    db: Session, wine_id: uuid.UUID, unit: ServingUnit, options: list[PriceOption]
) -> SuggestionOut | None:
    last = db.scalar(
        select(PriceSuggestion)
        .where(PriceSuggestion.wine_id == wine_id, PriceSuggestion.unit == unit)
        .order_by(PriceSuggestion.created_at.desc())
        .limit(1)
    )
    if last is None:
        return None
    return SuggestionOut(
        price=last.price,
        explanation=last.explanation,
        created_at=last.created_at,
        outdated=last.facts["options"] != [o.model_dump(mode="json") for o in options],
    )


def details(db: Session, wine_id: uuid.UUID, ai_available: bool) -> WinePricingDetails | None:
    settings = get_pricing_settings(db)
    found = wine_figures(db, settings, wine_id)
    if not found:
        return None
    units = {}
    for unit in ServingUnit:
        options = price_options(getattr(found[0], unit.value), settings)
        units[unit.value] = UnitDetails(
            options=options, suggestion=_suggestion(db, wine_id, unit, options)
        )
    costs = db.scalars(
        select(WineCost)
        .options(joinedload(WineCost.supplier))
        .where(WineCost.wine_id == wine_id)
        .order_by(WineCost.cost_date.desc(), WineCost.created_at.desc())
        .limit(20)
    )
    return WinePricingDetails(
        figures=found[0],
        costs=[
            CostOut(
                id=c.id,
                unit_cost=c.unit_cost,
                cost_date=c.cost_date,
                supplier=c.supplier.name if c.supplier else None,
            )
            for c in costs
        ],
        ai_available=ai_available,
        **units,
    )


# --- Asking the AI ---------------------------------------------------------------------------


def suggestion_facts(
    db: Session, wine: Wine, unit: ServingUnit, figures: UnitFigures, options: list[PriceOption]
) -> dict:
    """Everything the AI is told. No names of people, suppliers or other restaurants."""
    sales = dashboard(db, 90)
    sold = next((f for f in sales.wines if f.wine_id == wine.id), None)
    recorded = any(f.last_sold_on for f in sales.wines)
    settings = get_pricing_settings(db)
    return {
        "wine": {
            "producer": wine.producer,
            "name": wine.name,
            "vintage": wine.vintage,
            "color": wine.color.value,
            "country": wine.country,
            "region": wine.region,
            "bottle_size_ml": wine.bottle_size_ml,
        },
        "sold_as": unit.value,
        **figures.model_dump(mode="json"),
        "target_margin_percent": str(settings.target_margin_percent),
        "bottles_sold_90_days": _plain(sold.bottles) if recorded and sold else None,
        "glasses_sold_90_days": _plain(sold.glasses) if recorded and sold else None,
        "bottles_in_stock": _plain(sold.stock) if sold and sold.stock is not None else None,
        "options": [o.model_dump(mode="json") for o in options],
    }


def _plain(quantity: Decimal) -> str:
    return f"{quantity.normalize():f}"


def _numbers(text: str) -> set[Decimal]:
    found = set()
    for token in re.findall(r"\d+(?:[.,]\d+)*", text):
        try:
            found.add(Decimal(token.replace(",", "")))
        except InvalidOperation:
            continue
    return found


def check_advice(advice: PriceAdvice, facts: dict) -> Decimal:
    """The chosen price. AIError if it isn't an option or the text has a number of its own."""
    chosen = next((o for o in facts["options"] if o["kind"] == advice.choice), None)
    if chosen is None or not advice.explanation.strip():
        raise AIError(ai_errors.BAD_OUTPUT)
    given = _numbers(json.dumps(facts, ensure_ascii=False))
    given |= {n.quantize(Decimal(1)) for n in given}  # "61%" for 60.7
    # Small counts, such as "3 מסעדות", are words rather than figures.
    if any(n > 10 and n not in given for n in _numbers(advice.explanation)):
        raise AIError(ai_errors.BAD_OUTPUT)
    return Decimal(chosen["price"])
