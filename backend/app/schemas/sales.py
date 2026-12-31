import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field

from app.models import MovementType, SaleSource, ServingUnit
from app.schemas.common import Price, optional_text

Column = Annotated[int, Field(ge=0, le=500)]
Bottles = Annotated[Decimal, Field(ge=0, le=100_000, decimal_places=2, allow_inf_nan=False)]


class SaleLineIn(BaseModel):
    wine_id: uuid.UUID
    unit: ServingUnit
    quantity: int = Field(gt=0, le=10_000)
    unit_price: Price | None = None  # None: the menu price


class SalesIn(BaseModel):
    sold_on: date
    lines: Annotated[list[SaleLineIn], Field(min_length=1, max_length=300)]


class ColumnMapping(BaseModel):
    """Which column of the file holds what (0-based)."""

    item: Column
    quantity: Column
    date: Column | None = None
    unit_price: Column | None = None
    total: Column | None = None


class FileColumns(BaseModel):
    header: list[str]
    sample: list[list[str]]
    row_count: int
    mapping: dict[str, int | None]  # a suggestion; None where nothing fits
    remembered: bool  # the mapping was used for an earlier file


class ImportItem(BaseModel):
    """All rows of the file with the same item name."""

    key: str
    name: str
    quantity: Decimal
    total: Decimal | None
    wine_id: uuid.UUID | None
    unit: ServingUnit
    remembered: bool  # chosen by a person before, including "not a wine"
    sure: bool  # the suggested wine is remembered or has almost the same name


class RowProblem(BaseModel):
    line: int
    code: str


class ImportCheck(BaseModel):
    items: list[ImportItem]
    row_count: int
    problems: list[RowProblem]
    problem_count: int
    first_day: date | None
    last_day: date | None
    already_imported: int  # imported sales already recorded in these days


class ItemChoice(BaseModel):
    key: Annotated[str, Field(max_length=300)]
    wine_id: uuid.UUID | None  # None: leave it out
    unit: ServingUnit


class ImportOptions(BaseModel):
    mapping: ColumnMapping
    sold_on: date | None = None  # required when no column holds the date
    choices: Annotated[list[ItemChoice], Field(max_length=20_000)] = []


class BatchOut(BaseModel):
    id: uuid.UUID
    source: SaleSource
    recorded_at: datetime
    created_by: str | None
    filename: str | None
    first_day: date
    last_day: date
    bottles: Decimal
    glasses: Decimal
    total: Decimal


class WineFigures(BaseModel):
    wine_id: uuid.UUID
    name: str  # the wine may be archived, so not in the wine list
    bottles: Decimal  # sold in the period, by unit
    glasses: Decimal
    revenue: Decimal
    last_sold_on: date | None  # ever
    slow: bool
    stock: Decimal | None  # None: never counted or received
    counted_on: date | None
    days_left: int | None  # at the period's pace
    unit_cost: Decimal | None
    stock_value: Decimal | None


class Dashboard(BaseModel):
    days: int
    data_from: date | None  # first sale recorded, if it is later than the period's start
    revenue: Decimal
    bottles: Decimal
    glasses: Decimal
    stock_bottles: Decimal
    stock_value: Decimal
    without_cost: int  # wines in stock with no cost, missing from stock_value
    uncounted: int  # wines on the menu whose stock isn't known
    wines: list[WineFigures]


class CountLine(BaseModel):
    wine_id: uuid.UUID
    bottles: Bottles


class StockOut(BaseModel):
    wine_id: uuid.UUID
    bottles: Decimal
    counted_on: date | None


class CountIn(BaseModel):
    lines: Annotated[list[CountLine], Field(min_length=1, max_length=2000)]


class BreakageIn(BaseModel):
    wine_id: uuid.UUID
    bottles: Annotated[Bottles, Field(gt=0)]
    note: optional_text(200) = None


class MovementOut(BaseModel):
    id: uuid.UUID
    movement_type: MovementType
    quantity_delta: Decimal
    moved_at: datetime
    reference: str | None
