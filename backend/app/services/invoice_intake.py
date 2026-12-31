"""Taking in an invoice file, whether it was uploaded or came by email."""

import hashlib
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.storage import Storage
from app.models import Invoice, MailMessage
from app.services.invoice_files import EXTENSIONS, InvoiceFile


def folder(invoice: Invoice) -> str:
    return f"invoices/{invoice.restaurant_id}/{invoice.id}"


def page_key(invoice: Invoice, number: int) -> str:
    return f"{folder(invoice)}/page-{number}.jpg"


def file_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def already_have(db: Session, data: bytes) -> bool:
    found = select(Invoice.id).where(Invoice.file_hash == file_hash(data)).limit(1)
    return db.scalar(found) is not None


def store(
    db: Session,
    storage: Storage,
    restaurant_id: uuid.UUID,
    data: bytes,
    parsed: InvoiceFile,
    filename: str | None,
    email: MailMessage | None = None,
) -> Invoice:
    """Saves the files and adds the invoice, waiting to be read. The caller commits."""
    invoice = Invoice(
        id=uuid.uuid4(),
        restaurant_id=restaurant_id,
        original_filename=(filename or "").replace("\x00", "")[-300:] or None,
        media_type=parsed.media_type,
        file_hash=file_hash(data),
        page_count=len(parsed.pages),
        email=email,
    )
    invoice.original_file_path = f"{folder(invoice)}/original.{EXTENSIONS[parsed.media_type]}"
    storage.save(invoice.original_file_path, data)
    for number, page in enumerate(parsed.pages, start=1):
        storage.save(page_key(invoice, number), page)
    db.add(invoice)
    return invoice
