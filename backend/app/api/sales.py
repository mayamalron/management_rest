"""Sales: manual entry, import from a POS export, and the dashboard. Not for staff: it shows
costs and revenue."""

import hashlib
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Query, UploadFile, status
from pydantic import ValidationError
from sqlalchemy import case, delete, func, select
from sqlalchemy.orm import Session

from app.api.deps import menu_editor
from app.core.db import get_db
from app.core.timeutil import ISRAEL_TZ, today_local, utcnow
from app.models import Restaurant, Sale, SaleBatch, SaleSource, ServingUnit, User
from app.schemas.sales import (
    BatchOut,
    Dashboard,
    FileColumns,
    ImportCheck,
    ImportOptions,
    RowProblem,
    SalesIn,
)
from app.services import sales as service
from app.services.sales_file import (
    MAX_BYTES,
    SaleRow,
    SalesFileError,
    Table,
    evening_of,
    read_rows,
    read_table,
    suggest_mapping,
)
from app.services.stock import lock_wines, return_sold

router = APIRouter(prefix="/sales", tags=["sales"])

SHOWN_PROBLEMS = 20


def _invalid(code: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=code)


def _batches(db: Session, batch_id: uuid.UUID | None = None) -> list[BatchOut]:
    def quantity(unit: ServingUnit):
        return func.sum(case((Sale.unit == unit, Sale.quantity), else_=0))

    stmt = (
        select(
            SaleBatch,
            func.coalesce(User.full_name, User.email),
            func.min(Sale.sold_at),
            func.max(Sale.sold_at),
            quantity(ServingUnit.bottle),
            quantity(ServingUnit.glass),
            func.coalesce(func.sum(Sale.total), 0),
        )
        .join(Sale, Sale.batch_id == SaleBatch.id)
        .outerjoin(User, User.id == SaleBatch.created_by_id)
        .group_by(SaleBatch.id, User.id)
        .order_by(SaleBatch.recorded_at.desc())
        .limit(100)
    )
    if batch_id:
        stmt = stmt.where(SaleBatch.id == batch_id)
    return [
        BatchOut(
            id=b.id,
            source=b.source,
            recorded_at=b.recorded_at,
            created_by=user,
            filename=b.filename,
            first_day=first.astimezone(ISRAEL_TZ).date(),
            last_day=last.astimezone(ISRAEL_TZ).date(),
            bottles=bottles,
            glasses=glasses,
            total=total,
        )
        for b, user, first, last, bottles, glasses, total in db.execute(stmt)
    ]


@router.get("/dashboard", response_model=Dashboard)
def dashboard(
    days: Annotated[int, Query(ge=1, le=366)] = 30,
    db: Session = Depends(get_db),
    _user: User = Depends(menu_editor),
) -> Dashboard:
    return service.dashboard(db, days)


@router.get("/batches", response_model=list[BatchOut])
def list_batches(db: Session = Depends(get_db), _user: User = Depends(menu_editor)) -> list:
    return _batches(db)


@router.post("", response_model=BatchOut, status_code=status.HTTP_201_CREATED)
def add_sales(
    body: SalesIn, db: Session = Depends(get_db), user: User = Depends(menu_editor)
) -> BatchOut:
    if body.sold_on > today_local() or body.sold_on.year < 2000:
        raise _invalid("invalid_sale_date")
    wines = lock_wines(db, {line.wine_id for line in body.lines})
    if any(line.wine_id not in wines for line in body.lines):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="wine_not_found")
    batch = SaleBatch(
        id=uuid.uuid4(),
        restaurant_id=user.restaurant_id,
        source=SaleSource.manual,
        recorded_at=utcnow(),
        created_by_id=user.id,
    )
    at = evening_of(body.sold_on)
    sales = [
        service.new_sale(batch, wines[x.wine_id], x.unit, x.quantity, at, x.unit_price)
        for x in body.lines
    ]
    service.record(db, batch, sales, wines)
    db.commit()
    return _batches(db, batch.id)[0]


@router.delete("/batches/{batch_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_batch(
    batch_id: uuid.UUID, db: Session = Depends(get_db), _user: User = Depends(menu_editor)
) -> None:
    batch = db.scalar(select(SaleBatch).where(SaleBatch.id == batch_id).with_for_update())
    if batch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="sales_not_found")
    lock_wines(db, db.scalars(select(Sale.wine_id).where(Sale.batch_id == batch_id)))
    return_sold(db, batch)
    db.flush()
    db.execute(delete(Sale).where(Sale.batch_id == batch_id))
    db.delete(batch)
    db.commit()


# --- Import. The browser sends the file with each step, so nothing half-done is stored. ------


def read_upload(file: UploadFile) -> tuple[bytes, Table]:
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail="sales_file_too_large")
    try:
        return data, read_table(data)
    except SalesFileError as e:
        raise _invalid(e.code) from None


def _options(options: Annotated[str, Form()]) -> ImportOptions:
    try:
        return ImportOptions.model_validate_json(options)
    except ValidationError:
        raise _invalid("invalid") from None


def _rows(table: Table, options: ImportOptions) -> tuple[list[SaleRow], list[tuple[int, str]]]:
    day = options.sold_on
    if options.mapping.date is None and (day is None or day.year < 2000 or day > today_local()):
        raise _invalid("invalid_sale_date")
    return read_rows(table, options.mapping, options.sold_on)


def _imported_before(db: Session, data: bytes) -> bool:
    digest = hashlib.sha256(data).hexdigest()
    return bool(db.scalar(select(SaleBatch.id).where(SaleBatch.file_hash == digest).limit(1)))


@router.post("/import/columns", response_model=FileColumns)
def import_columns(
    file: UploadFile, db: Session = Depends(get_db), _user: User = Depends(menu_editor)
) -> FileColumns:
    """Step 1: what is in the file, and which column is probably which."""
    data, table = read_upload(file)
    if _imported_before(db, data):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="sales_file_exists")
    earlier = db.scalars(
        select(SaleBatch.columns)
        .where(SaleBatch.columns.is_not(None))
        .order_by(SaleBatch.recorded_at.desc())
        .limit(50)
    )
    before = next((c["mapping"] for c in earlier if c["header"] == table.header), None)
    return FileColumns(
        header=table.header,
        sample=[row for _, row in table.rows[:5]],
        row_count=len(table.rows),
        mapping=before or suggest_mapping(table.header),
        remembered=before is not None,
    )


@router.post("/import/check", response_model=ImportCheck)
def import_check(
    file: UploadFile,
    options: ImportOptions = Depends(_options),
    db: Session = Depends(get_db),
    _user: User = Depends(menu_editor),
) -> ImportCheck:
    """Step 2: the items to match with wines, and rows that can't be read. Stores nothing."""
    _, table = read_upload(file)
    rows, problems = _rows(table, options)
    times = [r.sold_at for r in rows]
    first = min(times).astimezone(ISRAEL_TZ).date() if times else None
    last = max(times).astimezone(ISRAEL_TZ).date() if times else None
    overlap = 0
    if first and last:
        day = func.date(func.timezone("Asia/Jerusalem", Sale.sold_at))
        overlap = db.scalar(
            select(func.count(Sale.id)).where(
                Sale.source == SaleSource.pos_import, day.between(first, last)
            )
        )
    return ImportCheck(
        items=service.match_items(db, rows),
        row_count=len(rows),
        problems=[RowProblem(line=n, code=code) for n, code in problems[:SHOWN_PROBLEMS]],
        problem_count=len(problems),
        first_day=first,
        last_day=last,
        already_imported=overlap,
    )


@router.post("/import", response_model=BatchOut, status_code=status.HTTP_201_CREATED)
def import_sales(
    file: UploadFile,
    options: ImportOptions = Depends(_options),
    db: Session = Depends(get_db),
    user: User = Depends(menu_editor),
) -> BatchOut:
    """Step 3: record the sales of the items matched with a wine."""
    data, table = read_upload(file)
    rows, _ = _rows(table, options)
    # One import at a time per restaurant, so a double click can't record a file twice.
    db.execute(select(Restaurant.id).where(Restaurant.id == user.restaurant_id).with_for_update())
    if _imported_before(db, data):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="sales_file_exists")
    choices = {c.key: c for c in options.choices}
    if not {service.item_key(r.item) for r in rows} <= choices.keys():
        raise _invalid("sales_items_missing")
    wine_ids = {c.wine_id for c in choices.values() if c.wine_id}
    wines = lock_wines(db, wine_ids)
    if wine_ids - wines.keys():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="wine_not_found")

    batch = SaleBatch(
        id=uuid.uuid4(),
        restaurant_id=user.restaurant_id,
        source=SaleSource.pos_import,
        recorded_at=utcnow(),
        created_by_id=user.id,
        filename=(file.filename or "").replace("\x00", "")[-300:] or None,
        file_hash=hashlib.sha256(data).hexdigest(),
        columns={"header": table.header, "mapping": options.mapping.model_dump()},
    )
    sales = []
    for r in rows:
        choice = choices[service.item_key(r.item)]
        if choice.wine_id:
            wine = wines[choice.wine_id]
            sales.append(
                service.new_sale(
                    batch, wine, choice.unit, r.quantity, r.sold_at, r.unit_price, r.total
                )
            )
    if not sales:
        raise _invalid("sales_nothing_matched")
    service.record(db, batch, sales, wines)
    service.remember_items(db, user.restaurant_id, choices)
    db.commit()
    return _batches(db, batch.id)[0]
