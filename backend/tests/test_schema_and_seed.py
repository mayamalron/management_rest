import json
from datetime import UTC, date, datetime
from decimal import Decimal

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import func, select

from app.core.timeutil import format_date_he
from app.models import Base, MenuListing, MenuPriceHistory, StockMovement, User, Wine, WineCost
from app.seed.__main__ import DATA_FILE, add_missing, seed


def test_models_match_migrations(connection):
    """Fails if someone changes a model without writing an Alembic migration."""
    ctx = MigrationContext.configure(connection, opts={"compare_type": True})
    diff = compare_metadata(ctx, Base.metadata)
    assert diff == [], diff


def _count(db, model, r) -> int:
    return db.scalar(select(func.count()).select_from(model).where(model.restaurant_id == r.id))


def test_seed_loads_the_restaurant_menu(db):
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    r = seed(db, "Seed-Owner@Example.com", "pw-for-test", data)
    db.flush()

    assert _count(db, Wine, r) == len(data["wines"]) == 114
    owner = db.scalar(select(User).where(User.restaurant_id == r.id))
    assert owner.email == "seed-owner@example.com"

    sections = db.execute(
        select(MenuListing.section, func.count(), func.sum(MenuListing.bottle_price))
        .where(MenuListing.restaurant_id == r.id)
        .group_by(MenuListing.section)
    ).all()
    # Counts and price totals of each section, checked against the printed menus.
    assert {s: (n, total) for s, n, total in sections} == {
        "לבנים": (60, Decimal(13377)),
        "מבעבעים": (4, Decimal(1731)),
        "רוזה": (8, Decimal(1424)),
        "כתום": (6, Decimal(1488)),
        "אדומים": (35, Decimal(9732)),
    }
    # One wine has no printed price, so it is not on the menu.
    assert _count(db, MenuPriceHistory, r) == 113
    # The menu doesn't list costs or stock, so none may be invented.
    assert _count(db, WineCost, r) == 0
    assert _count(db, StockMovement, r) == 0


def test_seed_supports_cost_stock_supplier_and_sold_out(db):
    wine = {"producer": "P", "name": "N", "color": "red", "section": "אדום", "bottle_price": 200}
    data = {
        "restaurant": "בדיקה",
        "suppliers": [{"name": "ספק"}],
        "wines": [
            wine | {"cost": 62.5, "supplier": 0, "stock": 6},
            wine | {"cost": 70, "sold_out": True},
        ],
    }
    r = seed(db, "full@example.com", "pw-for-test", data)
    db.flush()
    costs = db.scalars(
        select(WineCost).where(WineCost.restaurant_id == r.id).order_by(WineCost.unit_cost)
    ).all()
    assert [c.unit_cost for c in costs] == [Decimal("62.5"), Decimal(70)]
    assert costs[0].supplier_id is not None and costs[1].supplier_id is None
    stock = db.scalar(
        select(func.sum(StockMovement.quantity_delta)).where(StockMovement.restaurant_id == r.id)
    )
    assert stock == Decimal(6)
    sold_out = select(MenuListing).where(MenuListing.restaurant_id == r.id, MenuListing.sold_out)
    assert db.scalars(sold_out).one().sold_out_at is not None


def test_add_missing_keeps_existing_wines_as_they_are(db):
    wine = {"producer": "P", "name": "N", "color": "red", "section": "אדום", "bottle_price": 200}
    base = {"restaurant": "בדיקה", "suppliers": [], "wines": [wine | {"sold_out": True}]}
    r = seed(db, "missing@example.com", "pw-for-test", base)
    db.flush()
    wines = [
        wine | {"name": "חדש", "section": "אדומים"},
        wine | {"section": "אדומים", "bottle_price": 999},
        wine | {"name": "בלי מחיר", "bottle_price": None},
    ]
    assert add_missing(db, r, base | {"wines": wines}) == 2
    assert add_missing(db, r, base | {"wines": wines}) == 0  # safe to run again
    db.flush()
    stmt = (
        select(Wine.name, MenuListing)
        .join(Wine.listing)
        .where(Wine.restaurant_id == r.id)
        .order_by(MenuListing.display_order)
    )
    rows = [(n, m.section, m.bottle_price, m.sold_out) for n, m in db.execute(stmt)]
    assert rows == [("חדש", "אדומים", 200, False), ("N", "אדומים", 200, True)]
    assert _count(db, MenuPriceHistory, r) == 2


def test_hebrew_date_format():
    assert format_date_he(date(2026, 3, 7)) == "07/03/2026"
    # 22:30 UTC on 31/12 is already 01/01 in Israel (UTC+2 in winter).
    assert format_date_he(datetime(2026, 12, 31, 22, 30, tzinfo=UTC)) == "01/01/2027"
