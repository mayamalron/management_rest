import uuid
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, str_enum
from app.models.enums import PageFormat
from app.models.restaurant import User

DEFAULT_MENU_TITLE = "תפריט היין"


class MenuSettings(IdMixin, TenantMixin, TimestampMixin, Base):
    """How the printed menu is laid out (one row per restaurant, created on first change)."""

    __tablename__ = "menu_settings"
    __table_args__ = (
        UniqueConstraint("restaurant_id"),
        CheckConstraint(
            "page_format <> 'custom' OR (width_mm IS NOT NULL AND height_mm IS NOT NULL)",
            name="custom_needs_size",
        ),
    )

    title: Mapped[str] = mapped_column(String(100), default=DEFAULT_MENU_TITLE)
    page_format: Mapped[PageFormat] = mapped_column(
        str_enum(PageFormat, "page_format"), default=PageFormat.booklet_a5
    )
    width_mm: Mapped[int | None] = mapped_column(Integer)  # custom format only
    height_mm: Mapped[int | None] = mapped_column(Integer)
    # [{"name": section, "by_country": bool}] in menu order. Sections not listed come last.
    sections: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)


class GeneratedMenu(IdMixin, TenantMixin, TimestampMixin, Base):
    """A menu PDF that was produced. ``created_at`` is its date."""

    __tablename__ = "generated_menus"

    file_key: Mapped[str] = mapped_column(String(300))
    page_format: Mapped[PageFormat] = mapped_column(str_enum(PageFormat, "page_format"))
    page_count: Mapped[int] = mapped_column(Integer)
    wine_count: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64))  # to tell if the menu changed since
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    created_by: Mapped[User | None] = relationship()
