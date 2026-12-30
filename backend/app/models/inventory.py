import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, Money, Quantity, TenantMixin, TimestampMixin, str_enum
from app.models.enums import MovementType, SaleSource, ServingUnit
from app.models.wine import Wine


class StockMovement(IdMixin, TenantMixin, TimestampMixin, Base):
    """Append-only stock ledger, in bottles. Current stock of a wine = SUM(quantity_delta).

    A stock count is an ``adjustment`` (even of 0) that brings the sum to what was counted.
    """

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


class SaleBatch(IdMixin, TenantMixin, TimestampMixin, Base):
    """Sales entered or imported together. Can be deleted as a whole."""

    __tablename__ = "sale_batches"

    source: Mapped[SaleSource] = mapped_column(str_enum(SaleSource, "sale_batch_source"))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    filename: Mapped[str | None] = mapped_column(String(300))
    file_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    # {"header": [...], "mapping": {...}}: the next file with this header is mapped the same way.
    columns: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class PosItem(IdMixin, TenantMixin, TimestampMixin, Base):
    """What an item name in the POS export means, as a person chose it."""

    __tablename__ = "pos_items"
    __table_args__ = (UniqueConstraint("restaurant_id", "key"),)

    key: Mapped[str] = mapped_column(String(300))  # normalized item name
    wine_id: Mapped[uuid.UUID | None] = mapped_column(  # None: not a wine, leave it out
        ForeignKey("wines.id", ondelete="CASCADE")
    )
    unit: Mapped[ServingUnit] = mapped_column(str_enum(ServingUnit, "pos_item_unit"))


class Sale(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "sales"

    wine_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("wines.id", ondelete="CASCADE"), index=True
    )
    quantity: Mapped[Quantity]
    unit: Mapped[ServingUnit] = mapped_column(str_enum(ServingUnit, "serving_unit"))
    # ILS, as charged to the guest (including VAT). None when neither the file nor the menu has it.
    unit_price: Mapped[Money | None]
    total: Mapped[Money | None]
    batch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sale_batches.id", ondelete="CASCADE"), index=True
    )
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
