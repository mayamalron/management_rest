import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.db import get_db
from app.models import Role, User

router = APIRouter(prefix="/users", tags=["users"])


class UserListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str | None
    role: Role
    is_active: bool


@router.get("", response_model=list[UserListItem])
def list_users(
    db: Session = Depends(get_db), _owner: User = Depends(require_role(Role.owner))
) -> list[User]:
    """Users of the current restaurant. Owners only."""
    return list(db.scalars(select(User).order_by(User.email)))
