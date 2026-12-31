"""What other restaurants charge: entered by hand or imported from a CSV. Never scraped."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import menu_editor
from app.api.sales import SHOWN_PROBLEMS, read_upload
from app.core.db import get_db
from app.models import CompetitorPrice, Restaurant, User, Wine
from app.schemas.pricing import (
    CompetitorCheck,
    CompetitorFileColumns,
    CompetitorImportOptions,
    CompetitorImportResult,
    CompetitorPriceIn,
    CompetitorPriceOut,
)
from app.schemas.sales import RowProblem
from app.services import competitor_file as service
from app.services.sales import item_key

router = APIRouter(prefix="/competitor-prices", tags=["pricing"])


def _get(db: Session, price_id: uuid.UUID) -> CompetitorPrice:
    price = db.get(CompetitorPrice, price_id)
    if price is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="competitor_price_not_found")
    return price


def _check_wines(db: Session, wine_ids: set[uuid.UUID]) -> None:
    found = db.scalars(select(Wine.id).where(Wine.id.in_(wine_ids), Wine.archived_at.is_(None)))
    if wine_ids - set(found):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="wine_not_found")


@router.get("", response_model=list[CompetitorPriceOut])
def list_prices(db: Session = Depends(get_db), _user: User = Depends(menu_editor)) -> list:
    stmt = select(CompetitorPrice).order_by(
        CompetitorPrice.observed_on.desc(), CompetitorPrice.created_at.desc()
    )
    return list(db.scalars(stmt))


@router.post("", response_model=CompetitorPriceOut, status_code=status.HTTP_201_CREATED)
def add_price(
    body: CompetitorPriceIn, db: Session = Depends(get_db), user: User = Depends(menu_editor)
) -> CompetitorPrice:
    if body.wine_id:
        _check_wines(db, {body.wine_id})
    price = CompetitorPrice(restaurant_id=user.restaurant_id, **body.model_dump())
    db.add(price)
    db.commit()
    return price


@router.put("/{price_id}", response_model=CompetitorPriceOut)
def update_price(
    price_id: uuid.UUID,
    body: CompetitorPriceIn,
    db: Session = Depends(get_db),
    _user: User = Depends(menu_editor),
) -> CompetitorPrice:
    price = _get(db, price_id)
    if body.wine_id and body.wine_id != price.wine_id:
        _check_wines(db, {body.wine_id})
    for field, value in body.model_dump().items():
        setattr(price, field, value)
    db.commit()
    return price


@router.delete("/{price_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_price(
    price_id: uuid.UUID, db: Session = Depends(get_db), _user: User = Depends(menu_editor)
) -> None:
    db.delete(_get(db, price_id))
    db.commit()


# --- Import. As with sales, the browser sends the file with each step. -----------------------


def _options(options: Annotated[str, Form()]) -> CompetitorImportOptions:
    try:
        return CompetitorImportOptions.model_validate_json(options)
    except ValidationError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="invalid") from None


@router.post("/import/columns", response_model=CompetitorFileColumns)
def import_columns(file: UploadFile, _user: User = Depends(menu_editor)) -> CompetitorFileColumns:
    _, table = read_upload(file)
    return CompetitorFileColumns(
        header=table.header,
        sample=[row for _, row in table.rows[:5]],
        row_count=len(table.rows),
        mapping=service.suggest_mapping(table.header),
    )


@router.post("/import/check", response_model=CompetitorCheck)
def import_check(
    file: UploadFile,
    options: CompetitorImportOptions = Depends(_options),
    db: Session = Depends(get_db),
    _user: User = Depends(menu_editor),
) -> CompetitorCheck:
    """The wine names to match, and rows that can't be read. Stores nothing."""
    rows, problems = service.read_rows(read_upload(file)[1], options)
    return CompetitorCheck(
        items=service.match_items(db, rows),
        row_count=len(rows),
        problems=[RowProblem(line=n, code=code) for n, code in problems[:SHOWN_PROBLEMS]],
        problem_count=len(problems),
    )


@router.post("/import", response_model=CompetitorImportResult, status_code=status.HTTP_201_CREATED)
def import_prices(
    file: UploadFile,
    options: CompetitorImportOptions = Depends(_options),
    db: Session = Depends(get_db),
    user: User = Depends(menu_editor),
) -> CompetitorImportResult:
    rows, _ = service.read_rows(read_upload(file)[1], options)
    choices = {c.key: c.wine_id for c in options.choices}
    if not rows or not {item_key(r.wine) for r in rows} <= choices.keys():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="sales_items_missing")
    _check_wines(db, {wine_id for wine_id in choices.values() if wine_id})
    # One import at a time per restaurant, so a double click doesn't add everything twice.
    db.execute(select(Restaurant.id).where(Restaurant.id == user.restaurant_id).with_for_update())
    added, known = service.add_rows(db, user.restaurant_id, rows, choices)
    db.commit()
    return CompetitorImportResult(added=added, already_there=known)
