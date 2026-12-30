import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Integer, Numeric, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, Money, TenantMixin, TimestampMixin, str_enum
from app.models.enums import PriceRounding, ServingUnit


class PricingSettings(IdMixin, TenantMixin, TimestampMixin, Base):
    """One row per restaurant, created on first change."""

    __tablename__ = "pricing_settings"
    __table_args__ = (
        UniqueConstraint("restaurant_id"),
        CheckConstraint(
            "target_margin_percent >= 0 AND target_margin_percent < 100", name="target_range"
        ),
    )

    # The default matches a menu price of about 3 times the cost.
    target_margin_percent: Mapped[Decimal] = mapped_column(Numeric(4, 1), default=Decimal(60))
    competitor_gap_percent: Mapped[int] = mapped_column(Integer, default=20)
    rounding: Mapped[PriceRounding] = mapped_column(
        str_enum(PriceRounding, "price_rounding"), default=PriceRounding.nearest_5
    )


class PriceSuggestion(IdMixin, TenantMixin, TimestampMixin, Base):
    """What the AI advised, and the numbers it was given. Kept for auditing."""

    __tablename__ = "price_suggestions"

    wine_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("wines.id", ondelete="CASCADE"), index=True
    )
    unit: Mapped[ServingUnit] = mapped_column(str_enum(ServingUnit, "serving_unit"))
    price: Mapped[Money]
    explanation: Mapped[str] = mapped_column(Text)
    facts: Mapped[dict[str, Any]] = mapped_column(JSONB)
    raw: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
