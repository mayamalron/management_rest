import uuid
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, EmailStr, Field

from app.schemas.common import _blank_to_none, optional_text, required_text


class SupplierIn(BaseModel):
    name: required_text(200)
    contact_name: optional_text(200) = None
    phone: optional_text(50) = None
    email: Annotated[
        Annotated[EmailStr, Field(max_length=320)] | None, BeforeValidator(_blank_to_none)
    ] = None
    notes: optional_text(5000) = None


class SupplierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    contact_name: str | None
    phone: str | None
    email: str | None
    notes: str | None
