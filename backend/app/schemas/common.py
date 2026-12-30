"""Shared input types: trimmed text (blank becomes None) and ILS prices."""

from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints


def _blank_to_none(v: object) -> object:
    return None if isinstance(v, str) and not v.strip() else v


def _no_nul(v: str | None) -> str | None:
    if v is not None and "\x00" in v:  # PostgreSQL text can't store NUL
        raise ValueError("invalid character")
    return v


def required_text(max_length: int):
    return Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length),
        AfterValidator(_no_nul),
    ]


def optional_text(max_length: int):
    return Annotated[
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=max_length)] | None,
        BeforeValidator(_blank_to_none),
        AfterValidator(_no_nul),
    ]


# Menu prices in ILS. Sent as decimal strings; fits NUMERIC(12, 2).
# Always two decimals, so a price reads the same before and after it is stored.
Price = Annotated[
    Decimal,
    Field(gt=0, max_digits=9, decimal_places=2, allow_inf_nan=False),
    AfterValidator(lambda v: v.quantize(Decimal("0.01"))),
]
