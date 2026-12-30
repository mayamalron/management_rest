from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.timeutil import ISRAEL_TZ, today_local
from app.models import MenuListing
from tests.conftest import csrf_headers, login


@pytest.fixture
def tenant(make_tenant):
    return make_tenant("a")


@pytest.fixture
def post(client, tenant):
    """Logged in as floor staff, who may use the whole sold-out flow."""
    login(client, tenant.staff.email)
    return lambda path, body: client.post(
        f"/api/listings/{path}", json=body, headers=csrf_headers(client)
    )


def _listing_id(db, tenant) -> str:
    stmt = select(MenuListing.id).where(MenuListing.restaurant_id == tenant.restaurant.id)
    return str(db.scalar(stmt))


def _listing(client) -> dict:
    return client.get("/api/wines").json()[0]["listing"]


def test_mark_sold_out_and_undo(client, db, tenant, post):
    ids = {"listing_ids": [_listing_id(db, tenant)]}
    assert post("sold-out", ids).json() == {"changed_ids": ids["listing_ids"]}
    first = _listing(client)
    assert first["sold_out"] and first["sold_out_at"]

    # Marking again changes nothing and keeps the original time.
    assert post("sold-out", ids).json() == {"changed_ids": []}
    assert _listing(client) == first

    assert post("available", ids).json() == {"changed_ids": ids["listing_ids"]}
    assert _listing(client)["sold_out"] is False and _listing(client)["sold_out_at"] is None


def test_yesterdays_batch_is_dated_yesterday(client, db, tenant, post):
    yesterday = today_local() - timedelta(days=1)
    r = post(
        "sold-out",
        {"listing_ids": [_listing_id(db, tenant)], "sold_out_on": yesterday.isoformat()},
    )
    assert r.status_code == 200
    at = datetime.fromisoformat(_listing(client)["sold_out_at"])
    assert at.astimezone(ISRAEL_TZ).date() == yesterday


@pytest.mark.parametrize("days", [1, -32])
def test_date_out_of_range_rejected(db, tenant, post, days):
    day = (today_local() + timedelta(days=days)).isoformat()
    r = post("sold-out", {"listing_ids": [_listing_id(db, tenant)], "sold_out_on": day})
    assert r.status_code == 422


def test_batch_is_all_or_nothing_across_restaurants(client, db, tenant, post, make_tenant):
    other = _listing_id(db, make_tenant("b"))
    r = post("sold-out", {"listing_ids": [_listing_id(db, tenant), other]})
    assert (r.status_code, r.json()["detail"]) == (404, "listing_not_found")
    assert _listing(client)["sold_out"] is False
    db.expire_all()
    assert not any(db.scalars(select(MenuListing.sold_out)))


def test_requires_login_and_csrf(client, db, tenant):
    body = {"listing_ids": [_listing_id(db, tenant)]}
    assert client.post("/api/listings/sold-out", json=body).status_code == 401
    login(client, tenant.staff.email)
    assert client.post("/api/listings/sold-out", json=body).status_code == 403
