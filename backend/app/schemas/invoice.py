import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, model_validator

from app.models import DocumentType, InvoiceStatus, LineAction, WineColor
from app.schemas.common import optional_text

# As printed, so a total may be negative (a discount or a return).
Amount = Annotated[
    Decimal,
    Field(max_digits=10, decimal_places=2, allow_inf_nan=False),
    AfterValidator(lambda v: v.quantize(Decimal("0.01"))),
]
Cost = Annotated[Amount, Field(ge=0)]


class WineDraft(BaseModel):
    """Wine details that may still be incomplete. Checked as a WineIn when confirming."""

    producer: optional_text(200) = None
    name: optional_text(300) = None
    vintage: int | None = Field(default=None, ge=0, le=9999)
    color: WineColor | None = None
    country: optional_text(100) = None
    region: optional_text(200) = None
    grapes: optional_text(300) = None
    bottle_size_ml: int | None = Field(default=None, ge=0, le=100_000)


class LineIn(BaseModel):
    id: uuid.UUID | None = None  # None adds a line
    raw_text: optional_text(1000) = None
    action: LineAction
    quantity: int | None = Field(default=None, ge=-100_000, le=100_000)
    unit_cost: Cost | None = None
    line_total: Amount | None = None
    matched_wine_id: uuid.UUID | None = None
    wine: WineDraft = Field(default_factory=WineDraft)


class InvoiceIn(BaseModel):
    """The reviewed invoice. Lines that are missing here are removed."""

    supplier_id: uuid.UUID | None = None
    supplier_name: optional_text(200) = None  # a new supplier, when supplier_id is None
    invoice_number: optional_text(100) = None
    invoice_date: date | None = None
    prices_include_vat: bool | None = None
    vat_rate: Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)] | None = None
    subtotal_amount: Amount | None = None
    vat_amount: Amount | None = None
    total_amount: Amount | None = None
    lines: Annotated[list[LineIn], Field(max_length=500)]

    @model_validator(mode="after")
    def _no_repeats(self):
        ids = [line.id for line in self.lines if line.id]
        if len(ids) != len(set(ids)):
            raise ValueError("a line appears twice")
        return self


class LineOut(BaseModel):
    id: uuid.UUID
    raw_text: str
    action: LineAction
    quantity: int | None
    unit_cost: Decimal | None
    line_total: Decimal | None
    matched_wine_id: uuid.UUID | None
    match_confidence: Decimal | None
    wine: WineDraft
    uncertain: list[str]
    # Computed:
    net_unit_cost: Decimal | None  # before VAT
    last_cost: Decimal | None  # what the matched wine cost before this invoice
    adds_up: bool  # quantity x unit cost = line total


class InvoiceSummary(BaseModel):
    """What confirming does to the stock."""

    bottles: int
    new_wines: int
    net_total: Decimal


class FollowUp(BaseModel):
    """After confirming: a wine to add to the menu, or one that was sold out and is back."""

    wine_id: uuid.UUID
    listing_id: uuid.UUID | None  # set if the wine is on the menu, marked sold out
    suggested_price: Decimal | None


class InvoiceListItem(BaseModel):
    id: uuid.UUID
    status: InvoiceStatus
    reading: bool  # the AI is reading it right now
    error: str | None
    document_type: DocumentType
    supplier: str | None
    invoice_number: str | None
    invoice_date: date | None
    total_amount: Decimal | None
    filename: str | None
    email_from: str | None  # who sent it, if it came by email
    created_at: datetime


class InvoiceOut(InvoiceListItem):
    page_count: int
    supplier_id: uuid.UUID | None
    supplier_name: str | None
    prices_include_vat: bool | None
    vat_rate: Decimal | None
    subtotal_amount: Decimal | None
    vat_amount: Decimal | None
    lines: list[LineOut]
    warnings: list[str]
    summary: InvoiceSummary
    follow_ups: list[FollowUp]
