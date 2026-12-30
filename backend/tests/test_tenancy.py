"""Multi-tenant isolation: one restaurant must never see or change another's data."""

import pytest
from sqlalchemy import func, inspect, select

from app.core.db import TenantViolation, set_tenant
from app.models import Base, MenuListing, Supplier, User, Wine, WineColor
from tests.conftest import login


def test_every_business_table_has_restaurant_id():
    for table in Base.metadata.sorted_tables:
        if table.name == "restaurants":
            continue
        cols = table.c
        assert "restaurant_id" in cols, table.name
        assert "created_at" in cols and "updated_at" in cols, table.name


def test_api_lists_only_own_wines(client, make_tenant):
    a, b = make_tenant("a"), make_tenant("b")
    login(client, a.owner.email)
    wines = client.get("/api/wines").json()
    assert [w["id"] for w in wines] == [str(a.wine.id)]
    assert wines[0]["listing"]["bottle_price"] == "250.00"

    login(client, b.owner.email)
    assert [w["id"] for w in client.get("/api/wines").json()] == [str(b.wine.id)]


def test_api_lists_only_own_users(client, make_tenant):
    a, _b = make_tenant("a"), make_tenant("b")
    login(client, a.owner.email)
    emails = {u["email"] for u in client.get("/api/users").json()}
    assert emails == {a.owner.email, a.sommelier.email, a.staff.email}


def test_scoped_session_filters_selects_get_and_relationships(new_session, make_tenant):
    a, b = make_tenant("a"), make_tenant("b")
    s = new_session()
    set_tenant(s, a.restaurant.id)

    assert s.scalar(select(func.count()).select_from(Wine)) == 1
    assert s.get(Wine, b.wine.id) is None
    assert s.scalar(select(User).where(User.email == b.owner.email)) is None
    # Joined / related loads are filtered too.
    joined = s.scalars(select(MenuListing).join(Wine)).all()
    assert {m.wine_id for m in joined} == {a.wine.id}


def test_scoped_session_stamps_new_rows(new_session, make_tenant):
    a = make_tenant("a")
    s = new_session()
    set_tenant(s, a.restaurant.id)
    sup = Supplier(name="ספק חדש")
    s.add(sup)
    s.flush()
    assert sup.restaurant_id == a.restaurant.id


def test_scoped_session_refuses_foreign_rows(new_session, make_tenant):
    a, b = make_tenant("a"), make_tenant("b")
    s = new_session()
    set_tenant(s, a.restaurant.id)
    s.add(Wine(restaurant_id=b.restaurant.id, producer="X", name="Y", color=WineColor.red))
    with pytest.raises(TenantViolation):
        s.flush()


def test_scoped_bulk_update_does_not_touch_other_tenant(new_session, make_tenant, db):
    from sqlalchemy import update

    a, b = make_tenant("a"), make_tenant("b")
    s = new_session()
    set_tenant(s, a.restaurant.id)
    s.execute(update(Wine).values(notes="touched"))
    s.flush()
    db.expire_all()
    assert db.get(Wine, a.wine.id).notes == "touched"
    assert db.get(Wine, b.wine.id).notes is None
    assert inspect(db.get(Wine, b.wine.id)).persistent
