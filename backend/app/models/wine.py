import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, Money, TenantMixin, TimestampMixin, str_enum
from app.models.enums import WineColor


class Supplier(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "suppliers"
    __table_args__ = (UniqueConstraint("restaurant_id", "name"),)

    name: Mapped[str] = mapped_column(String(200))
    contact_name: Mapped[str | None] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(320))
    notes: Mapped[str | None] = mapped_column(Text)


class Wine(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "wines"
    __table_args__ = (
        CheckConstraint("vintage IS NULL OR (vintage BETWEEN 1800 AND 2200)", name="vintage_range"),
        CheckConstraint("bottle_size_ml > 0", name="bottle_size_positive"),
    )

    producer: Mapped[str] = mapped_column(String(200))
    name: Mapped[str] = mapped_column(String(300))
    vintage: Mapped[int | None] = mapped_column(SmallInteger)  # NULL = not specified
    color: Mapped[WineColor] = mapped_column(str_enum(WineColor, "wine_color"))
    country: Mapped[str | None] = mapped_column(String(100))
    region: Mapped[str | None] = mapped_column(String(200))
    grapes: Mapped[str | None] = mapped_column(String(300))
    bottle_size_ml: Mapped[int] = mapped_column(Integer, default=750, server_default="750")
    notes: Mapped[str | None] = mapped_column(Text)
    # Wines are archived, never deleted, so cost, price and sales history is kept.
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    costs: Mapped[list["WineCost"]] = relationship(back_populates="wine")
    listing: Mapped["MenuListing | None"] = relationship(back_populates="wine")


class WineCost(IdMixin, TenantMixin, TimestampMixin, Base):
    """Append-only cost history. Never update or delete rows: add a new one."""

    __tablename__ = "wine_costs"
    __table_args__ = (CheckConstraint("unit_cost >= 0", name="unit_cost_non_negative"),)

    wine_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("wines.id", ondelete="CASCADE"), index=True
    )
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("suppliers.id", ondelete="SET NULL")
    )
    unit_cost: Mapped[Money]  # ILS, pre-VAT, per bottle
    cost_date: Mapped[date] = mapped_column(Date)
    invoice_line_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("invoice_lines.id", ondelete="SET NULL")
    )

    wine: Mapped[Wine] = relationship(back_populates="costs")
    supplier: Mapped[Supplier | None] = relationship()


class MenuListing(IdMixin, TenantMixin, TimestampMixin, Base):
    """A wine's place on the menu (at most one per wine). Off the menu = ``is_active`` False."""

    __tablename__ = "menu_listings"
    __table_args__ = (
        CheckConstraint("bottle_price >= 0", name="bottle_price_non_negative"),
        CheckConstraint("glass_price IS NULL OR glass_price >= 0", name="glass_price_non_negative"),
        UniqueConstraint("wine_id"),
    )

    wine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("wines.id", ondelete="CASCADE"))
    section: Mapped[str] = mapped_column(String(100))
    bottle_price: Mapped[Money]
    glass_price: Mapped[Money | None]
    display_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    sold_out: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    sold_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    wine: Mapped[Wine] = relationship(back_populates="listing")
    price_history: Mapped[list["MenuPriceHistory"]] = relationship(
        back_populates="listing", order_by="MenuPriceHistory.changed_at.desc()"
    )


class MenuPriceHistory(IdMixin, TenantMixin, TimestampMixin, Base):
    """Append-only menu prices: one row when a listing is created and one per price change."""

    __tablename__ = "menu_price_history"

    listing_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("menu_listings.id", ondelete="CASCADE"), index=True
    )
    bottle_price: Mapped[Money]
    glass_price: Mapped[Money | None]
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    changed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    listing: Mapped[MenuListing] = relationship(back_populates="price_history")
