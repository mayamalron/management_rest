import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Wine
from app.schemas.wine import WineIn


def same_wine_exists(db: Session, data: WineIn, other_than: uuid.UUID | None = None) -> bool:
    """Is there a current wine with this producer, name, vintage and bottle size?"""
    stmt = select(Wine.id).where(
        func.lower(Wine.producer) == data.producer.lower(),
        func.lower(Wine.name) == data.name.lower(),
        Wine.vintage.is_not_distinct_from(data.vintage),
        Wine.bottle_size_ml == data.bottle_size_ml,
        Wine.archived_at.is_(None),
    )
    if other_than is not None:
        stmt = stmt.where(Wine.id != other_than)
    return db.scalar(stmt.limit(1)) is not None
