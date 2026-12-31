import uuid

import pytest

from app.core.timeutil import today_local
from app.models import Invoice, Supplier, Wine
from tests.conftest import csrf_headers, login

WINE = {
    "producer": "  פוראדורי ",
    "name": "טרולדגו",
    "vintage": 2021,
    "color": "red",
    "country": "איטליה",
    "region": "",
    "listing": {"section": "אדום", "bottle_price": "210.00", "glass_price": "48"},
}


@pytest.fixture
def tenant(make_tenant):
    return make_tenant("a")


@pytest.fixture
def api(client, tenant):
    """Logged in as the sommelier; adds the CSRF header."""
    login(client, tenant.sommelier.email)

    def call(method: str, path: str, json=None):
        return client.request(method, f"/api{path}", json=json, headers=csrf_headers(client))

    return call


def _prices(api, wine_id):
    rows = api("GET", f"/wines/{wine_id}/price-history").json()
    return [(r["bottle_price"], r["glass_price"]) for r in rows]


def test_create_wine_with_listing(api):
    r = api("POST", "/wines", WINE)
    assert r.status_code == 201
    w = r.json()
    assert w["producer"] == "פוראדורי" and w["region"] is None and w["bottle_size_ml"] == 750
    assert w["listing"]["bottle_price"] == "210.00" and w["listing"]["is_active"]
    assert api("GET", f"/wines/{w['id']}").json() == w
    assert _prices(api, w["id"]) == [("210.00", "48.00")]


def test_create_wine_without_listing(api):
    r = api("POST", "/wines", WINE | {"listing": None})
    assert r.status_code == 201 and r.json()["listing"] is None
    assert _prices(api, r.json()["id"]) == []


def test_new_listing_goes_to_the_end_of_its_section(api):
    first = api("POST", "/wines", WINE).json()
    second = api("POST", "/wines", WINE | {"vintage": 2022}).json()
    assert second["listing"]["display_order"] > first["listing"]["display_order"]
    ids = [w["id"] for w in api("GET", "/wines").json()]
    assert ids.index(first["id"]) < ids.index(second["id"])


def test_update_records_price_only_when_it_changes(api):
    w = api("POST", "/wines", WINE).json()
    url = f"/wines/{w['id']}"
    renamed = api("PUT", url, WINE | {"name": "טרולדגו רזרבה"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "טרולדגו רזרבה"
    assert renamed.json()["listing"]["display_order"] == w["listing"]["display_order"]
    assert len(_prices(api, w["id"])) == 1

    api("PUT", url, WINE | {"listing": WINE["listing"] | {"bottle_price": "225"}})
    api("PUT", url, WINE | {"listing": {"section": "אדום", "bottle_price": "225"}})
    assert _prices(api, w["id"]) == [("225.00", None), ("225.00", "48.00"), ("210.00", "48.00")]


def test_update_without_listing_leaves_it_alone_and_can_take_it_off_the_menu(api):
    w = api("POST", "/wines", WINE).json()
    url = f"/wines/{w['id']}"
    assert api("PUT", url, WINE | {"listing": None}).json()["listing"] == w["listing"]
    off = api("PUT", url, WINE | {"listing": WINE["listing"] | {"is_active": False}}).json()
    assert off["listing"]["is_active"] is False


def test_take_off_the_menu_and_put_back(api):
    w = api("POST", "/wines", WINE).json()
    url = f"/wines/{w['id']}/on-menu"
    off = api("PUT", url, {"on_menu": False})
    assert off.status_code == 200 and not off.json()["listing"]["is_active"]
    sections = api("GET", "/menu").json()["sections"]
    assert w["listing"]["id"] not in [x["listing_id"] for s in sections for x in s["wines"]]
    assert w["id"] in [x["id"] for x in api("GET", "/wines").json()]  # still in the wine list
    assert api("PUT", url, {"on_menu": True}).json() == w  # same place, same price
    assert _prices(api, w["id"]) == [("210.00", "48.00")]


def test_wine_without_a_price_needs_one_to_join_the_menu(api):
    w = api("POST", "/wines", WINE | {"listing": None}).json()
    url = f"/wines/{w['id']}"
    assert api("PUT", f"{url}/on-menu", {"on_menu": False}).status_code == 200
    r = api("PUT", f"{url}/on-menu", {"on_menu": True})
    assert r.status_code == 409 and r.json()["detail"] == "price_missing"
    r = api("PUT", f"{url}/listing", {"section": "אדום", "bottle_price": "180"})
    assert r.status_code == 200 and r.json()["listing"]["is_active"]
    assert {k: v for k, v in r.json().items() if k != "listing"} == {
        k: v for k, v in w.items() if k != "listing"
    }
    assert _prices(api, w["id"]) == [("180.00", None)]


def test_archived_wine_cannot_join_the_menu(api):
    w = api("POST", "/wines", WINE).json()
    api("DELETE", f"/wines/{w['id']}")
    assert api("PUT", f"/wines/{w['id']}/on-menu", {"on_menu": True}).status_code == 404
    assert api("PUT", f"/wines/{w['id']}/listing", WINE["listing"]).status_code == 404


def test_duplicate_wine_rejected(api):
    w = api("POST", "/wines", WINE).json()
    r = api("POST", "/wines", WINE)
    assert (r.status_code, r.json()["detail"]) == (409, "wine_exists")
    other = api("POST", "/wines", WINE | {"vintage": None}).json()
    assert api("POST", "/wines", WINE | {"vintage": None}).status_code == 409
    assert api("PUT", f"/wines/{other['id']}", WINE).status_code == 409
    assert api("PUT", f"/wines/{w['id']}", WINE).status_code == 200
    # An archived wine doesn't block adding it again.
    api("DELETE", f"/wines/{w['id']}")
    assert api("POST", "/wines", WINE).status_code == 201


@pytest.mark.parametrize(
    "bad",
    [
        {"producer": "   "},
        {"name": "x" * 301},
        {"name": "a\x00b"},
        {"color": "blue"},
        {"vintage": 1700},
        {"vintage": today_local().year + 1},
        {"bottle_size_ml": 0},
        {"listing": {"section": "אדום", "bottle_price": "0"}},
        {"listing": {"section": "אדום", "bottle_price": "-5"}},
        {"listing": {"section": "אדום", "bottle_price": "10.999"}},
        {"listing": {"section": "אדום", "bottle_price": "NaN"}},
        {"listing": {"section": "", "bottle_price": "10"}},
    ],
)
def test_invalid_wine_rejected(api, bad):
    assert api("POST", "/wines", WINE | bad).status_code == 422


def test_archive_hides_and_restore_brings_back_everything(api):
    w = api("POST", "/wines", WINE).json()
    assert api("DELETE", f"/wines/{w['id']}").status_code == 204
    assert w["id"] not in [x["id"] for x in api("GET", "/wines").json()]
    mark = api("POST", "/listings/sold-out", {"listing_ids": [w["listing"]["id"]]})
    assert mark.status_code == 404
    assert api("POST", f"/wines/{w['id']}/restore").json() == w
    assert w["id"] in [x["id"] for x in api("GET", "/wines").json()]


def test_supplier_crud(api):
    r = api("POST", "/suppliers", {"name": " יבואן ", "phone": "03-1234567", "email": ""})
    assert r.status_code == 201
    s = r.json()
    assert s["name"] == "יבואן" and s["email"] is None
    r = api("PUT", f"/suppliers/{s['id']}", {"name": "יבואן", "contact_name": "דני"})
    assert r.json()["contact_name"] == "דני" and r.json()["phone"] is None
    assert [x["id"] for x in api("GET", "/suppliers").json()] == [s["id"]]
    assert api("DELETE", f"/suppliers/{s['id']}").status_code == 204
    assert api("GET", "/suppliers").json() == []


def test_supplier_validation_and_duplicates(api):
    assert api("POST", "/suppliers", {"name": " "}).status_code == 422
    assert api("POST", "/suppliers", {"name": "A", "email": "nope"}).status_code == 422
    a = api("POST", "/suppliers", {"name": "Alpha"}).json()
    b = api("POST", "/suppliers", {"name": "Beta"}).json()
    r = api("POST", "/suppliers", {"name": "ALPHA"})
    assert (r.status_code, r.json()["detail"]) == (409, "supplier_exists")
    assert api("PUT", f"/suppliers/{b['id']}", {"name": "alpha"}).status_code == 409
    assert api("PUT", f"/suppliers/{a['id']}", {"name": "alpha"}).status_code == 200


def test_supplier_in_use_cannot_be_deleted(api, db, tenant):
    s = api("POST", "/suppliers", {"name": "Alpha"}).json()
    db.add(
        Invoice(
            restaurant_id=tenant.restaurant.id,
            supplier_id=uuid.UUID(s["id"]),
            original_file_path="x.pdf",
            media_type="application/pdf",
            file_hash="x",
            page_count=1,
        )
    )
    db.commit()
    r = api("DELETE", f"/suppliers/{s['id']}")
    assert (r.status_code, r.json()["detail"]) == (409, "supplier_in_use")


def test_staff_can_read_but_not_edit(client, tenant):
    login(client, tenant.staff.email)
    h = csrf_headers(client)
    wine = f"/api/wines/{tenant.wine.id}"
    assert client.get("/api/wines").status_code == 200
    assert client.get("/api/suppliers").status_code == 200
    assert client.post("/api/wines", json=WINE, headers=h).status_code == 403
    assert client.put(wine, json=WINE, headers=h).status_code == 403
    assert client.delete(wine, headers=h).status_code == 403
    assert client.post(f"{wine}/restore", headers=h).status_code == 403
    assert client.post("/api/suppliers", json={"name": "A"}, headers=h).status_code == 403


def test_other_restaurants_rows_are_not_found(api, db, make_tenant):
    b = make_tenant("b")
    supplier = Supplier(restaurant_id=b.restaurant.id, name="Alpha")
    db.add(supplier)
    db.commit()
    wine = f"/wines/{b.wine.id}"
    assert api("GET", wine).status_code == 404
    assert api("PUT", wine, WINE).status_code == 404
    assert api("DELETE", wine).status_code == 404
    assert api("POST", f"{wine}/restore").status_code == 404
    assert api("GET", f"{wine}/price-history").status_code == 404
    assert api("PUT", f"/suppliers/{supplier.id}", {"name": "X"}).status_code == 404
    assert api("DELETE", f"/suppliers/{supplier.id}").status_code == 404
    # Names are unique per restaurant, not globally.
    assert api("POST", "/suppliers", {"name": "Alpha"}).status_code == 201
    db.expire_all()
    assert db.get(Wine, b.wine.id).archived_at is None
