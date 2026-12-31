import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from app.core.timeutil import today_local
from app.models import PriceRounding, ServingUnit
from app.schemas.common import Price, optional_text, required_text
from app.schemas.sales import Column, RowProblem

Flag = Literal["low_margin", "cost_up", "above_market", "below_market"]
OptionKind = Literal["keep", "target", "middle", "market"]


def _observed(day: date) -> date:
    if day > today_local() or day.year < 2000:
        raise ValueError("not a day in the past")
    return day


ObservedOn = Annotated[date, AfterValidator(_observed)]


class PricingSettingsIO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    target_margin_percent: Annotated[Decimal, Field(ge=0, le=95, decimal_places=1)]
    competitor_gap_percent: Annotated[int, Field(ge=1, le=200)]
    rounding: PriceRounding


class UnitFigures(BaseModel):
    price: Decimal | None  # on the menu, including VAT
    cost: Decimal | None  # before VAT
    markup: Decimal | None  # price / cost
    margin_percent: Decimal | None  # gross, after VAT is taken off the price
    cost_when_priced: Decimal | None  # as known when this price was set
    competitor_median: Decimal | None
    competitor_count: int
    competitor_gap_percent: Decimal | None  # how far the price is from the median
    flags: list[Flag]


class WinePricing(BaseModel):
    wine_id: uuid.UUID
    unit_cost: Decimal | None
    cost_date: date | None
    bottle: UnitFigures
    glass: UnitFigures


class PricingOverview(BaseModel):
    settings: PricingSettingsIO
    vat_percent: Decimal
    glasses_per_bottle: Decimal  # of 750 ml
    wines: list[WinePricing]


class PriceOption(BaseModel):
    kind: OptionKind
    price: Decimal
    markup: Decimal | None
    margin_percent: Decimal | None


class SuggestionOut(BaseModel):
    price: Decimal
    explanation: str
    created_at: datetime
    outdated: bool  # the cost, price or competitors changed since


class CostOut(BaseModel):
    id: uuid.UUID
    unit_cost: Decimal
    cost_date: date
    supplier: str | None


class UnitDetails(BaseModel):
    options: list[PriceOption]
    suggestion: SuggestionOut | None


class WinePricingDetails(BaseModel):
    figures: WinePricing
    bottle: UnitDetails
    glass: UnitDetails
    costs: list[CostOut]
    ai_available: bool


class CostIn(BaseModel):
    unit_cost: Price  # before VAT


class SuggestIn(BaseModel):
    unit: ServingUnit


class CompetitorPriceIn(BaseModel):
    competitor_name: required_text(200)
    wine_id: uuid.UUID | None = None
    wine_text: optional_text(300) = None
    price: Price
    unit: ServingUnit
    observed_on: ObservedOn
    source: optional_text(1000) = None

    @model_validator(mode="after")
    def _names_a_wine(self):
        if self.wine_id is None and self.wine_text is None:
            raise ValueError("wine_id or wine_text is required")
        return self


class CompetitorPriceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    competitor_name: str
    wine_id: uuid.UUID | None
    wine_text: str | None
    price: Decimal
    unit: ServingUnit
    observed_on: date
    source: str | None


class CompetitorMapping(BaseModel):
    """Which column of the file holds what (0-based)."""

    wine: Column
    price: Column
    competitor: Column | None = None
    unit: Column | None = None
    date: Column | None = None
    source: Column | None = None


class CompetitorFileColumns(BaseModel):
    header: list[str]
    sample: list[list[str]]
    row_count: int
    mapping: dict[str, int | None]


class CompetitorItem(BaseModel):
    """All rows of the file with the same wine name."""

    key: str
    name: str
    count: int
    wine_id: uuid.UUID | None
    sure: bool


class CompetitorCheck(BaseModel):
    items: list[CompetitorItem]
    row_count: int
    problems: list[RowProblem]
    problem_count: int


class CompetitorChoice(BaseModel):
    key: Annotated[str, Field(max_length=300)]
    wine_id: uuid.UUID | None  # None: keep the price without a wine


class CompetitorImportOptions(BaseModel):
    mapping: CompetitorMapping
    competitor_name: optional_text(200) = None  # when no column holds it
    observed_on: ObservedOn | None = None  # when no column holds it
    choices: Annotated[list[CompetitorChoice], Field(max_length=20_000)] = []


class CompetitorImportResult(BaseModel):
    added: int
    already_there: int
