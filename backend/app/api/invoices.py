"""Supplier invoices. Owners and sommeliers only: invoices show costs."""

import hashlib
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, joinedload, selectinload

from app.ai import errors as ai_errors
from app.ai.client import InvoiceAI, get_invoice_ai
from app.ai.errors import AIError
from app.api.deps import menu_editor
from app.core.db import get_db
from app.core.storage import Storage, get_storage
from app.core.timeutil import utcnow
from app.models import DocumentType, Invoice, InvoiceStatus, Supplier, User, Wine
from app.schemas.invoice import (
    InvoiceIn,
    InvoiceListItem,
    InvoiceOut,
    LineOut,
    WineDraft,
)
from app.services import invoices as service
from app.services.invoice_files import EXTENSIONS, MAX_BYTES, InvalidFile, read_file
from app.services.invoice_math import line_adds_up
from app.services.wine_matching import match_lines

router = APIRouter(prefix="/invoices", tags=["invoices"])


def _get(db: Session, invoice_id: uuid.UUID, *, lock: bool = False) -> Invoice:
    if lock:
        db.execute(select(Invoice.id).where(Invoice.id == invoice_id).with_for_update())
    invoice = db.scalar(
        select(Invoice)
        .options(joinedload(Invoice.supplier), selectinload(Invoice.lines))
        .where(Invoice.id == invoice_id)
        .execution_options(populate_existing=True)
    )
    if invoice is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="invoice_not_found")
    return invoice


def _conflict(code: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, detail=code)


def _item(i: Invoice) -> dict:
    return {
        "id": i.id,
        "status": i.status,
        "reading": service.is_reading(i),
        "error": i.error_message,
        "document_type": i.document_type,
        "supplier": service.supplier_label(i),
        "invoice_number": i.invoice_number,
        "invoice_date": i.invoice_date,
        "total_amount": i.total_amount,
        "filename": i.original_filename,
        "created_at": i.created_at,
    }


def _out(db: Session, i: Invoice) -> InvoiceOut:
    matched = [line.matched_wine_id for line in i.lines if line.matched_wine_id]
    last_costs = service.latest_costs(db, matched, before=i) if matched else {}
    return InvoiceOut(
        **_item(i),
        page_count=i.page_count,
        supplier_id=i.supplier_id,
        supplier_name=i.supplier_name,
        prices_include_vat=i.prices_include_vat,
        vat_rate=i.vat_rate,
        subtotal_amount=i.subtotal_amount,
        vat_amount=i.vat_amount,
        lines=[
            LineOut(
                id=line.id,
                raw_text=line.raw_text,
                action=line.action,
                quantity=None if line.quantity is None else int(line.quantity),
                unit_cost=line.unit_cost,
                line_total=line.line_total,
                matched_wine_id=line.matched_wine_id,
                match_confidence=line.match_confidence,
                wine=WineDraft(**line.wine_draft),
                uncertain=line.uncertain,
                net_unit_cost=service.net_unit_cost(line, i),
                last_cost=last_costs.get(line.matched_wine_id),
                adds_up=line_adds_up(line.quantity, line.unit_cost, line.line_total),
            )
            for line in i.lines
        ],
        warnings=service.all_warnings(db, i),
        summary=service.summary(i),
        follow_ups=service.follow_ups(db, i),
    )


def _folder(invoice: Invoice) -> str:
    return f"invoices/{invoice.restaurant_id}/{invoice.id}"


def _page_key(invoice: Invoice, number: int) -> str:
    return f"{_folder(invoice)}/page-{number}.jpg"


@router.get("", response_model=list[InvoiceListItem])
def list_invoices(db: Session = Depends(get_db), _user: User = Depends(menu_editor)) -> list:
    stmt = (
        select(Invoice)
        .options(joinedload(Invoice.supplier))
        .order_by(Invoice.created_at.desc())
        .limit(200)
    )
    return [_item(i) for i in db.scalars(stmt)]


@router.post("", response_model=InvoiceOut, status_code=status.HTTP_201_CREATED)
def upload(
    file: UploadFile,
    db: Session = Depends(get_db),
    user: User = Depends(menu_editor),
    storage: Storage = Depends(get_storage),
) -> InvoiceOut:
    """Store the file. Reading it is a separate request, because it takes a while."""
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail="file_too_large")
    digest = hashlib.sha256(data).hexdigest()
    if db.scalar(select(Invoice.id).where(Invoice.file_hash == digest).limit(1)):
        raise _conflict("invoice_file_exists")
    try:
        parsed = read_file(data)
    except InvalidFile as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=e.code) from None

    invoice = Invoice(
        id=uuid.uuid4(),
        restaurant_id=user.restaurant_id,
        original_filename=(file.filename or "").replace("\x00", "")[-300:] or None,
        media_type=parsed.media_type,
        file_hash=digest,
        page_count=len(parsed.pages),
    )
    invoice.original_file_path = f"{_folder(invoice)}/original.{EXTENSIONS[parsed.media_type]}"
    storage.save(invoice.original_file_path, data)
    for number, page in enumerate(parsed.pages, start=1):
        storage.save(_page_key(invoice, number), page)
    db.add(invoice)
    db.commit()
    return _out(db, _get(db, invoice.id))


@router.get("/{invoice_id}", response_model=InvoiceOut)
def get_invoice(
    invoice_id: uuid.UUID, db: Session = Depends(get_db), _user: User = Depends(menu_editor)
) -> InvoiceOut:
    return _out(db, _get(db, invoice_id))


@router.get("/{invoice_id}/pages/{number}")
def page_image(
    invoice_id: uuid.UUID,
    number: int,
    db: Session = Depends(get_db),
    _user: User = Depends(menu_editor),
    storage: Storage = Depends(get_storage),
) -> Response:
    try:
        data = storage.read(_page_key(_get(db, invoice_id), number))
    except FileNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="invoice_not_found") from None
    return Response(
        data,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/{invoice_id}/read", response_model=InvoiceOut)
def read_with_ai(
    invoice_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(menu_editor),
    storage: Storage = Depends(get_storage),
    ai: InvoiceAI | None = Depends(get_invoice_ai),
) -> InvoiceOut:
    """Read the file with the AI and match its lines to wines.

    Takes up to a few minutes and goes on if the client leaves. A failure is stored on the
    invoice, which can be read again or filled in by hand.
    """
    if ai is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=ai_errors.NOT_CONFIGURED)
    invoice = _get(db, invoice_id)
    started = utcnow()
    claimed = db.execute(
        update(Invoice)
        .where(
            Invoice.id == invoice_id,
            Invoice.status.in_([InvoiceStatus.uploaded, InvoiceStatus.failed]),
            or_(
                Invoice.extraction_started_at.is_(None),
                Invoice.extraction_started_at < started - service.READING_TIMEOUT,
            ),
        )
        .values(extraction_started_at=started)
        .execution_options(synchronize_session=False)
    )
    db.commit()  # also frees the connection while the AI works
    if not claimed.rowcount:
        raise _conflict("invoice_not_readable")

    error, code = None, None
    try:
        result = _read_and_match(db, invoice, storage, ai)
    except AIError as e:
        code = e.code
    except Exception as e:  # don't leave the invoice "being read"
        error, code = e, ai_errors.UNAVAILABLE

    db.rollback()
    invoice = _get(db, invoice_id, lock=True)
    invoice.extraction_started_at = None
    if code:
        invoice.status, invoice.error_message = InvoiceStatus.failed, code
    else:
        supplier_id, extracted, matches, raw = result
        supplier = db.get(Supplier, supplier_id) if supplier_id else None
        service.store_extraction(invoice, supplier, extracted, matches, raw)
    db.commit()
    if error:
        raise error
    return _out(db, _get(db, invoice_id))


def _read_and_match(db: Session, invoice: Invoice, storage: Storage, ai: InvoiceAI):
    if invoice.media_type == "application/pdf":
        key, media_type = invoice.original_file_path, "application/pdf"
    else:  # upright and of a size and type the AI accepts
        key, media_type = _page_key(invoice, 1), "image/jpeg"
    db.commit()  # don't hold a connection while the AI works
    reply = ai.read_invoice(storage.read(key), media_type)
    extracted = reply.output
    if extracted.document_type == DocumentType.other and not extracted.lines:
        raise AIError(ai_errors.NOT_AN_INVOICE)

    lines = service.lines_to_match(extracted)
    supplier = service.find_supplier(db, extracted.supplier_name)
    supplier_id = supplier.id if supplier else None
    before = service.confirmed_matches(db, supplier_id, list(lines.values()))
    wines = list(
        db.scalars(select(Wine).where(Wine.archived_at.is_(None)).order_by(Wine.created_at))
    )
    db.commit()
    found, raw_matching = match_lines(list(lines.values()), wines, before, ai)
    raw = {"reading": reply.raw, "matching": raw_matching}
    return supplier_id, extracted, dict(zip(lines, found, strict=True)), raw


@router.put("/{invoice_id}", response_model=InvoiceOut)
def save_review(
    invoice_id: uuid.UUID,
    body: InvoiceIn,
    db: Session = Depends(get_db),
    _user: User = Depends(menu_editor),
) -> InvoiceOut:
    """Save the reviewed (or hand-filled) details. Changes no stock or costs."""
    invoice = _get(db, invoice_id, lock=True)
    if invoice.status == InvoiceStatus.confirmed:
        raise _conflict("invoice_already_confirmed")
    if service.is_reading(invoice):
        raise _conflict("invoice_being_read")
    if body.supplier_id and db.get(Supplier, body.supplier_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="supplier_not_found")
    line_ids = {line.id for line in body.lines if line.id}
    if not line_ids <= {line.id for line in invoice.lines}:
        raise _conflict("invoice_changed")
    wine_ids = {line.matched_wine_id for line in body.lines if line.matched_wine_id}
    if wine_ids and len(set(db.scalars(select(Wine.id).where(Wine.id.in_(wine_ids))))) != len(
        wine_ids
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="wine_not_found")
    service.save_review(invoice, body)
    db.commit()
    return _out(db, _get(db, invoice_id))


@router.post("/{invoice_id}/confirm", response_model=InvoiceOut)
def confirm(
    invoice_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(menu_editor)
) -> InvoiceOut:
    """Receive the stock and record the costs of a reviewed invoice."""
    invoice = _get(db, invoice_id, lock=True)
    try:
        service.confirm(db, invoice, user)
    except service.ConfirmError as e:
        db.rollback()
        raise _conflict(e.code) from None
    db.commit()
    return _out(db, _get(db, invoice_id))


@router.delete("/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_invoice(
    invoice_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(menu_editor),
    storage: Storage = Depends(get_storage),
) -> None:
    """Only before confirming. A confirmed invoice is the source of stock and costs."""
    invoice = _get(db, invoice_id, lock=True)
    if invoice.status == InvoiceStatus.confirmed:
        raise _conflict("invoice_already_confirmed")
    keys = [_page_key(invoice, n) for n in range(1, invoice.page_count + 1)]
    keys.append(invoice.original_file_path)
    db.delete(invoice)
    db.commit()
    for key in keys:
        storage.delete(key)
