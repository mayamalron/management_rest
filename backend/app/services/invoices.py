"""Invoice flow: read by the AI -> reviewed by a person -> confirmed into stock and costs."""

import uuid
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from pydantic import ValidationError
from rapidfuzz import fuzz
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, joinedload

from app.ai.schemas import ExtractedInvoice, ExtractedLine
from app.core.timeutil import today_local, utcnow
from app.models import (
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    LineAction,
    MovementType,
    Restaurant,
    StockMovement,
    Supplier,
    User,
    Wine,
    WineCost,
)
from app.schemas.invoice import FollowUp, InvoiceIn, InvoiceSummary, WineDraft
from app.schemas.wine import WineIn
from app.services import invoice_math as calc
from app.services.wine_matching import LineToMatch, Match, normalize
from app.services.wines import same_wine_exists

# Longer than the AI client's timeouts and retries: by then the reading has died.
READING_TIMEOUT = timedelta(minutes=20)


class ConfirmError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def is_reading(invoice: Invoice) -> bool:
    started = invoice.extraction_started_at
    return started is not None and utcnow() - started < READING_TIMEOUT


# --- Storing what the AI read -----------------------------------------------------------


def _date(text: str | None) -> date | None:
    try:
        return date.fromisoformat(text or "")
    except ValueError:
        return None


def _cut(text: str | None, length: int) -> str | None:
    return (text or "").replace("\x00", "").strip()[:length] or None


def _draft(x: ExtractedLine) -> WineDraft:
    return WineDraft(
        producer=_cut(x.producer, 200),
        name=_cut(x.name, 300),
        vintage=x.vintage if x.vintage and 1800 <= x.vintage <= 2200 else None,
        color=x.color,
        country=_cut(x.country, 100),
        region=_cut(x.region, 200),
        grapes=_cut(x.grapes, 300),
        bottle_size_ml=x.bottle_size_ml
        if x.bottle_size_ml and 0 < x.bottle_size_ml <= 30_000
        else 750,
    )


def lines_to_match(extracted: ExtractedInvoice) -> dict[int, LineToMatch]:
    """The wine lines, by their position on the invoice."""
    return {
        i: LineToMatch(x.raw_text, x.producer, x.name, x.vintage, x.color, x.bottle_size_ml)
        for i, x in enumerate(extracted.lines)
        if x.is_wine
    }


def confirmed_matches(
    db: Session, supplier_id: uuid.UUID | None, lines: Sequence[LineToMatch]
) -> dict[str, uuid.UUID]:
    """The wine that was chosen last time for the same text from the same supplier."""
    if supplier_id is None or not lines:
        return {}
    rows = db.execute(
        select(InvoiceLine.raw_text, InvoiceLine.matched_wine_id)
        .join(InvoiceLine.invoice)
        .where(
            Invoice.supplier_id == supplier_id,
            Invoice.status == InvoiceStatus.confirmed,
            InvoiceLine.matched_wine_id.is_not(None),
            InvoiceLine.action != LineAction.skip,
        )
        .order_by(Invoice.confirmed_at)
    )
    return {normalize(text): wine_id for text, wine_id in rows if normalize(text)}


def _company(name: str) -> str:
    return " ".join(w for w in normalize(name).split() if w not in {"בעמ", "ltd", "חברת"})


def find_supplier(db: Session, name: str | None) -> Supplier | None:
    wanted = _company(name or "")
    if not wanted:
        return None
    suppliers = list(db.scalars(select(Supplier)))
    scored = [(fuzz.ratio(_company(s.name), wanted), i) for i, s in enumerate(suppliers)]
    score, i = max(scored, default=(0, 0))
    return suppliers[i] if score >= 90 else None


def store_extraction(
    invoice: Invoice,
    supplier: Supplier | None,
    extracted: ExtractedInvoice,
    matches: dict[int, Match | None],
    raw: dict[str, Any],
) -> None:
    vat = calc.parse_number(extracted.vat_percent)
    invoice.document_type = extracted.document_type
    invoice.supplier = supplier
    invoice.supplier_name = _cut(extracted.supplier_name, 200)
    invoice.invoice_number = _cut(extracted.invoice_number, 100)
    invoice.invoice_date = _date(extracted.invoice_date)
    invoice.prices_include_vat = extracted.prices_include_vat
    invoice.vat_rate = vat if vat is not None and 0 <= vat <= 100 else None
    invoice.subtotal_amount = _money(extracted.subtotal)
    invoice.vat_amount = _money(extracted.vat_amount)
    invoice.total_amount = _money(extracted.total)
    invoice.raw_ai_output = raw
    invoice.error_message = None
    invoice.status = InvoiceStatus.extracted
    invoice.lines = [
        _line(i, x, matches.get(i), invoice) for i, x in enumerate(extracted.lines[:500])
    ]


def _money(text: str | None) -> Decimal | None:
    value = calc.parse_number(text)
    return None if value is None else calc.round_money(value)


def _line(i: int, x: ExtractedLine, match: Match | None, invoice: Invoice) -> InvoiceLine:
    quantity, unit_cost = calc.parse_number(x.quantity), _money(x.unit_cost)
    uncertain = set(x.uncertain_fields)
    if quantity is not None and (quantity != int(quantity) or abs(quantity) > 100_000):
        quantity = None
    if unit_cost is not None and unit_cost < 0:
        unit_cost = None
    if x.is_wine:
        uncertain |= {
            name
            for name, value in (("quantity", quantity), ("unit_cost", unit_cost))
            if value is None
        }
    action = LineAction.skip
    if x.is_wine:
        action = LineAction.match if match else LineAction.create
    return InvoiceLine(
        restaurant_id=invoice.restaurant_id,
        line_no=i + 1,
        raw_text=_cut(x.raw_text, 1000) or "",
        quantity=quantity,
        unit_cost=unit_cost,
        line_total=_money(x.line_total),
        matched_wine_id=match.wine_id if match else None,
        match_confidence=match.confidence if match else None,
        action=action,
        wine_draft=_draft(x).model_dump(mode="json"),
        uncertain=sorted(uncertain),
    )


# --- Review -----------------------------------------------------------------------------


NUMBER_FIELDS = ("quantity", "unit_cost", "line_total")


def save_review(invoice: Invoice, body: InvoiceIn) -> None:
    """Replace the invoice with the reviewed version. The caller checked the ids."""
    for field, value in body.model_dump(exclude={"lines"}).items():
        setattr(invoice, field, value)
    existing = {line.id: line for line in invoice.lines}
    lines = []
    for number, data in enumerate(body.lines, start=1):
        line = existing.get(data.id) if data.id else None
        if line is None:
            line = InvoiceLine(restaurant_id=invoice.restaurant_id, uncertain=[])
        wine_id = data.matched_wine_id if data.action == LineAction.match else None
        if wine_id != line.matched_wine_id:  # chosen by a person
            line.match_confidence = Decimal(1) if wine_id else None
        draft = data.wine.model_dump(mode="json")
        old = (line.wine_draft or {}) | {k: getattr(line, k) for k in NUMBER_FIELDS}
        new = draft | {k: getattr(data, k) for k in NUMBER_FIELDS}
        # What a person corrected is no longer uncertain.
        line.uncertain = [f for f in line.uncertain if old.get(f) == new.get(f)]
        line.line_no = number
        line.raw_text = data.raw_text or ""
        line.action = data.action
        line.quantity = data.quantity
        line.unit_cost = data.unit_cost
        line.line_total = data.line_total
        line.matched_wine_id = wine_id
        line.wine_draft = draft
        lines.append(line)
    invoice.lines = lines
    invoice.error_message = None
    invoice.status = InvoiceStatus.reviewed


def net_unit_cost(line: InvoiceLine, invoice: Invoice) -> Decimal | None:
    """Cost of one bottle before VAT; worked out from the line total if it isn't printed."""
    unit = line.unit_cost
    if unit is None and line.line_total is not None and line.quantity:
        unit = line.line_total / line.quantity
    return calc.net_cost(unit, invoice)


def latest_costs(
    db: Session, wine_ids: Sequence[uuid.UUID] | None = None, before: Invoice | None = None
) -> dict[uuid.UUID, Decimal]:
    """Newest cost per wine (of all wines by default), leaving out costs from ``before``."""
    stmt = (
        select(WineCost.wine_id, WineCost.unit_cost)
        .ext(distinct_on(WineCost.wine_id))
        .order_by(WineCost.wine_id, WineCost.cost_date.desc(), WineCost.created_at.desc())
    )
    if wine_ids is not None:
        stmt = stmt.where(WineCost.wine_id.in_(wine_ids))
    if before is not None:
        own = [line.id for line in before.lines]
        stmt = stmt.where(
            or_(WineCost.invoice_line_id.is_(None), WineCost.invoice_line_id.not_in(own))
        )
    return {wine_id: cost for wine_id, cost in db.execute(stmt)}


def _same_number(db: Session, invoice: Invoice) -> list[Invoice]:
    """Other invoices with this number that may be from the same supplier."""
    if not invoice.invoice_number:
        return []
    others = db.scalars(
        select(Invoice)
        .options(joinedload(Invoice.supplier))
        .where(Invoice.invoice_number == invoice.invoice_number, Invoice.id != invoice.id)
    )
    name = _company(supplier_label(invoice) or "")
    return [o for o in others if _company(supplier_label(o) or "") == name]


def supplier_label(invoice: Invoice) -> str | None:
    return invoice.supplier.name if invoice.supplier else invoice.supplier_name


def all_warnings(db: Session, invoice: Invoice) -> list[str]:
    found = ["duplicate_number"] if _same_number(db, invoice) else []
    received = [line for line in invoice.lines if line.action != LineAction.skip]
    if any(net_unit_cost(line, invoice) is None for line in received):
        found.append("missing_cost")
    return found + calc.warnings(invoice)


def summary(invoice: Invoice) -> InvoiceSummary:
    lines = [line for line in invoice.lines if line.action != LineAction.skip]
    new = {_wine_key(line) for line in lines if line.action == LineAction.create}
    return InvoiceSummary(
        bottles=sum(int(line.quantity or 0) for line in lines),
        new_wines=len(new),
        net_total=sum(
            ((net_unit_cost(x, invoice) or Decimal(0)) * (x.quantity or 0) for x in lines),
            Decimal(0),
        ).quantize(calc.CENT),
    )


def _wine_key(line: InvoiceLine) -> tuple:
    d = line.wine_draft
    return (
        normalize(d.get("producer")),
        normalize(d.get("name")),
        d.get("vintage"),
        d.get("bottle_size_ml") or 750,
    )


# --- Confirming -------------------------------------------------------------------------


def confirm(db: Session, invoice: Invoice, user: User) -> None:
    """Create wines and the supplier, receive the stock and record the costs. All or nothing.

    The caller holds a lock on the invoice and commits.
    """
    if invoice.status == InvoiceStatus.confirmed:
        raise ConfirmError("invoice_already_confirmed")
    if invoice.status != InvoiceStatus.reviewed:
        raise ConfirmError("invoice_not_reviewed")
    # One confirmation at a time per restaurant, so two can't create the same wine or supplier.
    db.execute(
        select(Restaurant.id).where(Restaurant.id == invoice.restaurant_id).with_for_update()
    )

    lines = [line for line in invoice.lines if line.action != LineAction.skip]
    if not lines or not supplier_label(invoice):
        raise ConfirmError("invoice_incomplete")
    if any(not line.quantity or line.quantity < 0 for line in lines):
        raise ConfirmError("invoice_incomplete")
    costs = {line.id: net_unit_cost(line, invoice) for line in lines}
    if invoice.prices_include_vat is None and any(costs.values()):
        raise ConfirmError("invoice_incomplete")
    if any(o.status == InvoiceStatus.confirmed for o in _same_number(db, invoice)):
        raise ConfirmError("invoice_number_exists")

    if invoice.supplier is None:
        invoice.supplier = _get_or_create_supplier(db, invoice)
    _set_wines(db, lines)

    now = utcnow()
    reference = f"חשבונית {invoice.invoice_number or invoice.original_filename or ''}".strip()
    for line in lines:
        db.add(
            StockMovement(
                restaurant_id=invoice.restaurant_id,
                wine_id=line.matched_wine_id,
                quantity_delta=line.quantity,
                movement_type=MovementType.received,
                moved_at=now,
                reference=reference[:300],
                invoice_line_id=line.id,
            )
        )
        # Free bottles go into stock but say nothing about the wine's cost.
        if costs[line.id]:
            db.add(
                WineCost(
                    restaurant_id=invoice.restaurant_id,
                    wine_id=line.matched_wine_id,
                    supplier_id=invoice.supplier.id,
                    unit_cost=costs[line.id],
                    cost_date=invoice.invoice_date or today_local(),
                    invoice_line_id=line.id,
                )
            )
    invoice.status = InvoiceStatus.confirmed
    invoice.confirmed_at = now
    invoice.confirmed_by_id = user.id


def _get_or_create_supplier(db: Session, invoice: Invoice) -> Supplier:
    name = invoice.supplier_name
    found = db.scalar(select(Supplier).where(func.lower(Supplier.name) == name.lower()))
    if found is None:
        found = Supplier(restaurant_id=invoice.restaurant_id, name=name)
        db.add(found)
        db.flush()
    return found


def _set_wines(db: Session, lines: Sequence[InvoiceLine]) -> None:
    """Point every line at its wine, creating new wines once each."""
    created: dict[tuple, Wine] = {}
    for line in lines:
        if line.action == LineAction.match:
            wine = db.get(Wine, line.matched_wine_id) if line.matched_wine_id else None
            if wine is None or wine.archived_at:
                raise ConfirmError("invoice_incomplete")
            continue
        key = _wine_key(line)
        if key not in created:
            try:
                data = WineIn(**{k: v for k, v in line.wine_draft.items() if v is not None})
            except ValidationError:
                raise ConfirmError("invoice_incomplete") from None
            if same_wine_exists(db, data):
                raise ConfirmError("invoice_wine_exists")
            wine = Wine(restaurant_id=line.restaurant_id, **data.model_dump(exclude={"listing"}))
            db.add(wine)
            db.flush()
            created[key] = wine
        line.matched_wine_id = created[key].id


def follow_ups(db: Session, invoice: Invoice) -> list[FollowUp]:
    if invoice.status != InvoiceStatus.confirmed:
        return []
    costs: dict[uuid.UUID, Decimal | None] = {}
    for line in invoice.lines:
        if line.action != LineAction.skip and line.matched_wine_id:
            costs[line.matched_wine_id] = net_unit_cost(line, invoice) or costs.get(
                line.matched_wine_id
            )
    wines = db.scalars(
        select(Wine)
        .options(joinedload(Wine.listing))
        .where(Wine.id.in_(costs), Wine.archived_at.is_(None))
    )
    by_id = {w.id: w for w in wines}
    markup = None
    result = []
    for wine_id, cost in costs.items():
        wine = by_id.get(wine_id)
        if wine is None:
            continue
        listing = wine.listing
        if listing and listing.is_active:
            if listing.sold_out:
                result.append(
                    FollowUp(wine_id=wine_id, listing_id=listing.id, suggested_price=None)
                )
            continue
        if cost:
            markup = markup or _markup(db)
        price = calc.suggest_price(cost, markup) if cost else None
        result.append(FollowUp(wine_id=wine_id, listing_id=None, suggested_price=price))
    return result


def _markup(db: Session) -> Decimal:
    costs = latest_costs(db)
    wines = db.scalars(
        select(Wine)
        .join(Wine.listing)
        .options(joinedload(Wine.listing))
        .where(Wine.id.in_(costs), Wine.archived_at.is_(None))
    )
    return calc.typical_markup(
        (w.listing.bottle_price, costs[w.id]) for w in wines if w.listing.is_active
    )
