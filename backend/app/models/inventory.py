import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, Money, Quantity, TenantMixin, TimestampMixin, str_enum
from app.models.enums import MovementType, SaleSource, ServingUnit
from app.models.wine import Wine


class StockMovement(IdMixin, TenantMixin, TimestampMixin, Base):
    """Stock ledger. Current stock of a wine = SUM(quantity_delta). Quantities in bottles."""

    __tablename__ = "stock_movements"

    wine_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("wines.id", ondelete="CASCADE"), index=True
    )
    quantity_delta: Mapped[Quantity]
    movement_type: Mapped[MovementType] = mapped_column(str_enum(MovementType, "movement_type"))
    moved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reference: Mapped[str | None] = mapped_column(String(300))
    invoice_line_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("invoice_lines.id", ondelete="SET NULL")
    )
    sale_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sales.id", ondelete="SET NULL"))

    wine: Mapped[Wine] = relationship()


class Sale(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "sales"

    wine_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("wines.id", ondelete="CASCADE"), index=True
    )
    quantity: Mapped[Quantity]
    unit: Mapped[ServingUnit] = mapped_column(str_enum(ServingUnit, "serving_unit"))
    unit_price: Mapped[Money]  # ILS, as charged to the guest
    sold_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    source: Mapped[SaleSource] = mapped_column(str_enum(SaleSource, "sale_source"))

    wine: Mapped[Wine] = relationship()


class CompetitorPrice(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "competitor_prices"

    competitor_name: Mapped[str] = mapped_column(String(200))
    wine_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("wines.id", ondelete="SET NULL"), index=True
    )
    wine_text: Mapped[str | None] = mapped_column(String(300))  # when not matched to a Wine
    price: Mapped[Money]
    unit: Mapped[ServingUnit] = mapped_column(str_enum(ServingUnit, "serving_unit"))
    observed_on: Mapped[date] = mapped_column(Date)
    source: Mapped[str | None] = mapped_column(Text)  # URL or notes

    wine: Mapped[Wine | None] = relationship()
