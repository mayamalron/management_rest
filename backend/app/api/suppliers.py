import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import current_user, menu_editor
from app.core.db import get_db
from app.models import Invoice, Supplier, User, WineCost
from app.schemas.supplier import SupplierIn, SupplierOut

router = APIRouter(prefix="/suppliers", tags=["suppliers"])


def _get(db: Session, supplier_id: uuid.UUID) -> Supplier:
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="supplier_not_found")
    return supplier


def _save(db: Session, supplier: Supplier) -> Supplier:
    duplicate = HTTPException(status.HTTP_409_CONFLICT, detail="supplier_exists")
    with db.no_autoflush:
        same_name = select(Supplier.id).where(
            func.lower(Supplier.name) == supplier.name.lower(), Supplier.id != supplier.id
        )
        if db.scalar(same_name.limit(1)) is not None:
            raise duplicate
    try:
        db.add(supplier)
        db.commit()
    except IntegrityError:  # the same name was added at the same moment
        db.rollback()
        raise duplicate from None
    return supplier


@router.get("", response_model=list[SupplierOut])
def list_suppliers(
    db: Session = Depends(get_db), _user: User = Depends(current_user)
) -> list[Supplier]:
    return list(db.scalars(select(Supplier).order_by(func.lower(Supplier.name))))


@router.post("", response_model=SupplierOut, status_code=status.HTTP_201_CREATED)
def create_supplier(
    body: SupplierIn, db: Session = Depends(get_db), user: User = Depends(menu_editor)
) -> Supplier:
    return _save(
        db, Supplier(id=uuid.uuid4(), restaurant_id=user.restaurant_id, **body.model_dump())
    )


@router.put("/{supplier_id}", response_model=SupplierOut)
def update_supplier(
    supplier_id: uuid.UUID,
    body: SupplierIn,
    db: Session = Depends(get_db),
    _user: User = Depends(menu_editor),
) -> Supplier:
    supplier = _get(db, supplier_id)
    for field, value in body.model_dump().items():
        setattr(supplier, field, value)
    return _save(db, supplier)


@router.delete("/{supplier_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_supplier(
    supplier_id: uuid.UUID, db: Session = Depends(get_db), _user: User = Depends(menu_editor)
) -> None:
    """Only an unused supplier can be deleted, so invoices and costs keep their supplier."""
    supplier = _get(db, supplier_id)
    used = select(
        exists().where(Invoice.supplier_id == supplier_id)
        | exists().where(WineCost.supplier_id == supplier_id)
    )
    if db.scalar(used):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="supplier_in_use")
    db.delete(supplier)
    db.commit()
