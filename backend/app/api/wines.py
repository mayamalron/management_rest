"""Read-only wine list (phase 1). Full CRUD arrives in phase 2."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import current_user
from app.core.db import get_db
from app.models import User, Wine
from app.schemas.wine import WineOut

router = APIRouter(prefix="/wines", tags=["wines"])


@router.get("", response_model=list[WineOut])
def list_wines(db: Session = Depends(get_db), _user: User = Depends(current_user)) -> list[Wine]:
    stmt = (
        select(Wine)
        .options(selectinload(Wine.listings))
        .order_by(Wine.color, Wine.country, Wine.region, Wine.producer, Wine.name)
    )
    return list(db.scalars(stmt))
