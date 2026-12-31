import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, Money, Quantity, TenantMixin, TimestampMixin, str_enum
from app.models.enums import DocumentType, InvoiceStatus, LineAction
from app.models.mail import MailMessage
from app.models.wine import Supplier, Wine


class Invoice(IdMixin, TenantMixin, TimestampMixin, Base):
    """A supplier document. Amounts here and on its lines are as printed on it.

    ``app.services.invoice_math`` turns them into pre-VAT costs, using the two VAT fields.
    """

    __tablename__ = "invoices"

    supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("suppliers.id", ondelete="SET NULL"), index=True
    )
    invoice_number: Mapped[str | None] = mapped_column(String(100))
    invoice_date: Mapped[date | None] = mapped_column(Date)
    supplier_name: Mapped[str | None] = mapped_column(String(200))  # as printed
    document_type: Mapped[DocumentType] = mapped_column(
        str_enum(DocumentType, "document_type"),
        default=DocumentType.invoice,
        server_default="invoice",
    )
    original_file_path: Mapped[str] = mapped_column(String(500))
    original_filename: Mapped[str | None] = mapped_column(String(300))
    media_type: Mapped[str] = mapped_column(String(50))
    file_hash: Mapped[str] = mapped_column(String(64), index=True)  # spots a repeated upload
    email_id: Mapped[uuid.UUID | None] = mapped_column(  # the email it came in
        ForeignKey("mail_messages.id", ondelete="SET NULL"), index=True
    )
    page_count: Mapped[int] = mapped_column(Integer)
    status: Mapped[InvoiceStatus] = mapped_column(
        str_enum(InvoiceStatus, "invoice_status"), default=InvoiceStatus.uploaded
    )
    prices_include_vat: Mapped[bool | None] = mapped_column(Boolean)
    vat_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))  # percent
    subtotal_amount: Mapped[Money | None]  # before VAT
    vat_amount: Mapped[Money | None]
    total_amount: Mapped[Money | None]  # including VAT
    raw_ai_output: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_message: Mapped[str | None] = mapped_column(Text)  # an error code, see app.ai.errors
    # Set while the AI is reading the file, so it isn't read twice at once.
    extraction_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    supplier: Mapped[Supplier | None] = relationship()
    email: Mapped[MailMessage | None] = relationship()
    lines: Mapped[list["InvoiceLine"]] = relationship(
        back_populates="invoice", order_by="InvoiceLine.line_no", cascade="all, delete-orphan"
    )


class InvoiceLine(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "invoice_lines"

    invoice_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"), index=True
    )
    line_no: Mapped[int] = mapped_column(Integer)
    raw_text: Mapped[str] = mapped_column(Text)
    quantity: Mapped[Quantity | None]
    unit_cost: Mapped[Money | None]  # per bottle
    line_total: Mapped[Money | None]
    matched_wine_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("wines.id", ondelete="SET NULL")
    )
    match_confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))  # 0.000 – 1.000
    action: Mapped[LineAction] = mapped_column(str_enum(LineAction, "line_action"))
    # Details as read from the document (a WineDraft); used when the action is "create".
    wine_draft: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # Names of fields the AI was not sure about.
    uncertain: Mapped[list[str]] = mapped_column(JSONB, default=list)

    invoice: Mapped[Invoice] = relationship(back_populates="lines")
    matched_wine: Mapped[Wine | None] = relationship()
