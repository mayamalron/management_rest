"""All invoice arithmetic. The AI only copies printed numbers; nothing here comes from it."""

import re
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from statistics import median

from app.core.config import get_settings
from app.models import DocumentType, Invoice

CENT = Decimal("0.01")
MAX_AMOUNT = Decimal(10_000_000)
MIN_PRICED_WINES = 5


def parse_number(text: str | None) -> Decimal | None:
    """'₪1,234.50' -> 1234.50. None if it isn't one plain number of a sensible size."""
    cleaned = re.sub(r"[\s,₪%\u200e\u200f]", "", text or "").replace("−", "-")
    if cleaned.endswith("-"):  # Hebrew software prints 50- for minus 50
        cleaned = "-" + cleaned[:-1]
    if not re.fullmatch(r"-?\d+(\.\d+)?", cleaned):
        return None
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        return None
    return value if abs(value) < MAX_AMOUNT else None


def round_money(value: Decimal) -> Decimal:
    return value.quantize(CENT, ROUND_HALF_UP)


def vat_percent(invoice: Invoice) -> Decimal:
    return invoice.vat_rate if invoice.vat_rate is not None else get_settings().default_vat_percent


def net_cost(amount: Decimal | None, invoice: Invoice) -> Decimal | None:
    """An amount printed on this invoice, before VAT."""
    if amount is None:
        return None
    if invoice.prices_include_vat:
        amount = amount / (1 + vat_percent(invoice) / 100)
    return round_money(amount)


def _differ(a: Decimal, b: Decimal, tolerance: Decimal) -> bool:
    return abs(a - b) > tolerance


def warnings(invoice: Invoice) -> list[str]:
    """Things a person should look at. None of them blocks confirming."""
    found = []
    if invoice.document_type != DocumentType.invoice:
        found.append(f"is_{invoice.document_type.value}")
    if invoice.prices_include_vat is None:
        found.append("vat_unknown")

    totals = [line.line_total for line in invoice.lines]
    if any(t is not None and t < 0 for t in totals):
        found.append("has_discount")
    expected = invoice.total_amount if invoice.prices_include_vat else invoice.subtotal_amount
    if expected is None:
        found.append("no_total")
    elif None in totals:
        found.append("lines_without_total")
    # Suppliers round each line, so allow a little per line.
    elif _differ(sum(totals), expected, max(Decimal("0.5"), CENT * 5 * len(totals))):
        found.append("lines_dont_add_up")

    parts = (invoice.subtotal_amount, invoice.vat_amount, invoice.total_amount)
    if None not in parts and _differ(parts[0] + parts[1], parts[2], Decimal("0.5")):
        found.append("vat_doesnt_add_up")
    return found


def line_adds_up(quantity: Decimal | None, unit: Decimal | None, total: Decimal | None) -> bool:
    if None in (quantity, unit, total):
        return True
    # The printed unit price may be rounded to the cent.
    return not _differ(quantity * unit, total, max(Decimal("0.05"), abs(quantity) * CENT))


def typical_markup(priced: Iterable[tuple[Decimal, Decimal]]) -> Decimal:
    """Median of menu price / cost over (price, cost) pairs, or the default if there are few."""
    ratios = [price / cost for price, cost in priced if cost > 0]
    if len(ratios) < MIN_PRICED_WINES:
        return get_settings().default_markup
    return median(ratios)


def suggest_price(cost: Decimal, markup: Decimal) -> Decimal:
    """Rounded to the nearest 5 shekels."""
    return round_money((cost * markup / 5).quantize(Decimal(1), ROUND_HALF_UP) * 5)
