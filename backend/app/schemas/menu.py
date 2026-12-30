import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import PageFormat
from app.schemas.common import required_text

SizeMm = Annotated[int, Field(ge=100, le=600)]


class MenuSettingsIn(BaseModel):
    title: required_text(100)
    page_format: PageFormat
    width_mm: SizeMm | None = None
    height_mm: SizeMm | None = None

    @model_validator(mode="after")
    def _size_only_for_custom(self) -> Self:
        if self.page_format != PageFormat.custom:
            self.width_mm = self.height_mm = None
        elif self.width_mm is None or self.height_mm is None:
            raise ValueError("custom format needs a width and a height")
        return self


class MenuSettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: str
    page_format: PageFormat
    width_mm: int | None
    height_mm: int | None


class ArrangedWine(BaseModel):
    listing_id: uuid.UUID
    producer: str
    name: str
    vintage: int | None
    country: str | None
    sold_out: bool


class ArrangedSectionOut(BaseModel):
    name: str
    by_country: bool
    wines: list[ArrangedWine]


class GeneratedMenuOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    created_by: str | None
    page_format: PageFormat
    page_count: int
    wine_count: int


class MenuOut(BaseModel):
    settings: MenuSettingsOut
    sections: list[ArrangedSectionOut]
    # Newest first. ``up_to_date``: the newest one matches the menu as it is now.
    history: list[GeneratedMenuOut]
    up_to_date: bool


class SectionOrderIn(BaseModel):
    name: required_text(100)
    by_country: bool
    listing_ids: Annotated[list[uuid.UUID], Field(max_length=2000)]


class MenuOrderIn(BaseModel):
    sections: Annotated[list[SectionOrderIn], Field(min_length=1, max_length=100)]

    @model_validator(mode="after")
    def _no_repeats(self) -> Self:
        names = [s.name for s in self.sections]
        ids = [i for s in self.sections for i in s.listing_ids]
        if len(names) != len(set(names)) or len(ids) != len(set(ids)):
            raise ValueError("a section or a wine appears twice")
        return self
