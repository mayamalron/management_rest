"""All pricing arithmetic. Menu prices include VAT, costs don't. Nothing here comes from the AI."""

from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from app.core.config import get_settings
from app.models import PriceRounding, ServingUnit
from app.services.invoice_math import round_money

TENTH = Decimal("0.1")
STEPS = {
    PriceRounding.nearest_1: (1, 0),
    PriceRounding.nearest_5: (5, 0),
    PriceRounding.nearest_10: (10, 0),
    PriceRounding.ending_9: (10, 9),
}


def vat_factor() -> Decimal:
    return 1 + get_settings().default_vat_percent / 100


def cost_of(unit: ServingUnit, bottle_cost: Decimal, bottle_size_ml: int) -> Decimal:
    if unit == ServingUnit.bottle:
        return bottle_cost
    glasses = get_settings().glasses_per_bottle * bottle_size_ml / 750
    return round_money(bottle_cost / glasses)


def margin(price: Decimal, cost: Decimal) -> Decimal:
    """Gross margin in percent, not rounded."""
    net = price / vat_factor()
    return (net - cost) / net * 100


def margin_shown(price: Decimal, cost: Decimal) -> Decimal:
    return margin(price, cost).quantize(TENTH, ROUND_HALF_UP)


def markup_shown(price: Decimal, cost: Decimal) -> Decimal | None:
    return (price / cost).quantize(TENTH, ROUND_HALF_UP) if cost > 0 else None


def menu_round(price: Decimal, rounding: PriceRounding, *, up: bool = False) -> Decimal:
    """A sensible menu price: the nearest one, or with ``up`` the first that isn't lower."""
    step, ending = STEPS[rounding]
    steps = ((price - ending) / step).quantize(Decimal(1), ROUND_CEILING if up else ROUND_HALF_UP)
    result = steps * step + ending
    return round_money(result if result > 0 else Decimal(step if ending == 0 else ending))


def price_for_margin(cost: Decimal, target_percent: Decimal) -> Decimal:
    return cost / (1 - target_percent / 100) * vat_factor()
