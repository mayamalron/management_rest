import json
from datetime import UTC, date, datetime
from decimal import Decimal

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import func, select

from app.core.timeutil import format_date_he
from app.models import Base, MenuListing, StockMovement, User, Wine, WineCost
from app.seed.__main__ import DATA_FILE, seed


def test_models_match_migrations(connection):
    """Fails if someone changes a model without writing an Alembic migration."""
    ctx = MigrationContext.configure(connection, opts={"compare_type": True})
    diff = compare_metadata(ctx, Base.metadata)
    assert diff == [], diff


def test_seed_creates_demo_restaurant(db):
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    r = seed(db, "Seed-Owner@Test.local", "pw-for-test", data)
    db.flush()

    n = len(data["wines"])
    assert n >= 30
    assert db.scalar(select(func.count()).select_from(Wine).where(Wine.restaurant_id == r.id)) == n
    owner = db.scalar(select(User).where(User.restaurant_id == r.id))
    assert owner.email == "seed-owner@test.local"
    assert (
        db.scalar(select(func.count()).select_from(WineCost).where(WineCost.restaurant_id == r.id))
        == n
    )
    sold_out = db.scalars(
        select(MenuListing).where(MenuListing.restaurant_id == r.id, MenuListing.sold_out)
    ).all()
    assert len(sold_out) == 1
    stock = db.scalar(
        select(func.sum(StockMovement.quantity_delta)).where(StockMovement.restaurant_id == r.id)
    )
    assert stock == Decimal(sum(w["stock"] for w in data["wines"]))
    cost = db.scalar(select(WineCost.unit_cost).limit(1))
    assert isinstance(cost, Decimal)


def test_hebrew_date_format():
    assert format_date_he(date(2026, 3, 7)) == "07/03/2026"
    # 22:30 UTC on 31/12 is already 01/01 in Israel (UTC+2 in winter).
    assert format_date_he(datetime(2026, 12, 31, 22, 30, tzinfo=UTC)) == "01/01/2027"
