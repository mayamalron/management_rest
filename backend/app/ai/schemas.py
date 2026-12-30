"""What the AI returns. Numbers are strings exactly as printed: code parses and computes them."""

from typing import Literal

from pydantic import BaseModel, Field

from app.models import DocumentType, WineColor

LineField = Literal[
    "producer", "name", "vintage", "color", "bottle_size_ml", "quantity", "unit_cost", "line_total"
]


class ExtractedLine(BaseModel):
    raw_text: str = Field(description="The item description exactly as printed, in its language")
    is_wine: bool = Field(
        description="False for delivery, deposits, discounts, glassware, spirits, beer, food"
    )
    producer: str | None = Field(description="Winery, in Hebrew letters")
    name: str | None = Field(description="Wine name without producer, vintage and size, in Hebrew")
    vintage: int | None = Field(description="Four digits, or null if not printed")
    color: WineColor | None
    country: str | None = Field(description="In Hebrew")
    region: str | None = Field(description="In Hebrew")
    grapes: str | None = Field(description="In Hebrew, separated by commas")
    bottle_size_ml: int | None = Field(description="Null if not printed")
    quantity: str | None = Field(description="Number of bottles, not cases")
    unit_cost: str | None = Field(description="Price of one bottle after the line's discount")
    line_total: str | None = Field(description="Total of the line as printed")
    uncertain_fields: list[LineField] = Field(
        description="Fields that were hard to read or that you inferred"
    )


class ExtractedInvoice(BaseModel):
    document_type: DocumentType
    supplier_name: str | None = Field(description="The seller, not the restaurant")
    invoice_number: str | None
    invoice_date: str | None = Field(description="YYYY-MM-DD")
    prices_include_vat: bool | None = Field(
        description="Whether the line prices include VAT; null if it can't be told"
    )
    vat_percent: str | None = Field(description="VAT rate as printed, such as 18")
    subtotal: str | None = Field(description="Total before VAT")
    vat_amount: str | None
    total: str | None = Field(description="Total to pay including VAT")
    lines: list[ExtractedLine]


class LineMatch(BaseModel):
    line: int
    wine: int | None = Field(description="Number of the same wine in the list, or null")
    confidence: Literal["high", "medium", "low"]


class MatchResult(BaseModel):
    matches: list[LineMatch]


class PriceAdvice(BaseModel):
    choice: Literal["keep", "target", "middle", "market"] = Field(
        description="The kind of the price you recommend, from the options"
    )
    explanation: str = Field(description="Why, in Hebrew, in two to four short sentences")
