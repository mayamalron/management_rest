from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin


class Mailbox(IdMixin, TenantMixin, TimestampMixin, Base):
    """How far the invoice mailbox was read. Its address and password are in the settings."""

    __tablename__ = "mailboxes"
    __table_args__ = (UniqueConstraint("restaurant_id"),)

    address: Mapped[str] = mapped_column(String(320))
    # IMAP numbers messages upwards; the numbers start again when uid_validity changes.
    uid_validity: Mapped[int | None] = mapped_column(BigInteger)
    last_uid: Mapped[int] = mapped_column(BigInteger, default=0)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # and it worked
    error: Mapped[str | None] = mapped_column(String(50))  # a code; None if the last check worked


class MailMessage(IdMixin, TenantMixin, TimestampMixin, Base):
    """An email that arrived in the invoice mailbox. Its invoices point to it."""

    __tablename__ = "mail_messages"
    __table_args__ = (UniqueConstraint("restaurant_id", "content_hash"),)

    content_hash: Mapped[str] = mapped_column(String(64))  # so it is never taken in twice
    sender: Mapped[str] = mapped_column(String(300))  # as claimed by the email
    subject: Mapped[str] = mapped_column(String(300))
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    invoice_count: Mapped[int] = mapped_column(Integer, default=0)
    # [{"filename": str | None, "code": str}]: what a person has to handle.
    problems: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    needs_attention: Mapped[bool] = mapped_column(Boolean, default=False)
