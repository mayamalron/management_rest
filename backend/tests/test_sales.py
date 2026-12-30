import json
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.core.timeutil import ISRAEL_TZ, today_local, utcnow
from app.models import (
    MenuListing,
    MovementType,
    PosItem,
    Sale,
    StockMovement,
    Wine,
    WineColor,
    WineCost,
)
from app.schemas.sales import ColumnMapping
from app.services.sales_file import SalesFileError, read_rows, read_table, suggest_mapping
from tests.conftest import csrf_headers, login

SAMPLE = (Path(__file__).parents[1] / "fixtures" / "pos_sales.csv").read_bytes()
D = Decimal


# --- Reading files ---------------------------------------------------------------------------


def test_finds_the_table_under_the_titles():
    table = read_table(SAMPLE)
    assert table.header == ["תאריך", "שם פריט", "כמות", "מחיר", 'סה"כ']
    assert len(table.rows) == 7 and table.rows[0][0] == 4
    assert suggest_mapping(table.header) == {
        "item": 1, "quantity": 2, "date": 0, "total": 4, "unit_price": 3,
    }  # fmt: skip


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1255", "utf-16"])
@pytest.mark.parametrize("delimiter", [",", ";", "\t"])
def test_encodings_and_delimiters(encoding, delimiter):
    text = delimiter.join(["פריט", "כמות"]) + "\r\n" + delimiter.join(["יין", "3"])
    table = read_table(text.encode(encoding))
    assert (table.header, table.rows[0][1]) == (["פריט", "כמות"], ["יין", "3"])


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"PK\x03\x04rest", "sales_file_excel"),
        (b"", "sales_file_unreadable"),
        (b"\x89PNG\r\n\x1a\n\x00\x00", "sales_file_unreadable"),
        (b"just text\nmore text", "sales_file_unreadable"),
        (b"item,quantity\n", "sales_file_empty"),
    ],
)
def test_unusable_files(data, code):
    with pytest.raises(SalesFileError, match=code):
        read_table(data)


def _rows(lines: str, sold_on=None, **mapping):
    table = read_table(("item,quantity,when,price,total\n" + lines).encode())
    fields = {"item": 0, "quantity": 1} | mapping
    return read_rows(table, ColumnMapping(**fields), sold_on)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("01/12/2025", datetime(2025, 12, 1, 22, 0)),
        ("1.12.25", datetime(2025, 12, 1, 22, 0)),
        ("2025-12-01T19:05:00", datetime(2025, 12, 1, 19, 5)),
        ("01-12-2025 09:30", datetime(2025, 12, 1, 9, 30)),
        ("13/13/2025", None),
        ("01/12/2099", None),
        ("yesterday", None),
    ],
)
def test_dates_are_day_first(text, expected):
    rows, problems = _rows(f"x,1,{text},1,1", date=2)
    if expected is None:
        assert not rows and problems == [(2, "bad_date")]
    else:
        assert rows[0].sold_at == expected.replace(tzinfo=ISRAEL_TZ)


def test_prices_and_unusable_rows():
    day = date(2025, 12, 1)
    lines = "a,3,,,100\nb,2,,50,\nc,x,,1,1\nd,0,,1,1\n,5,,1,1\ne,1,,,"
    rows, problems = _rows(lines, day, unit_price=3, total=4)
    assert [(r.item, r.unit_price, r.total) for r in rows] == [
        ("a", D("33.33"), D("100.00")),  # the total stays exact
        ("b", D("50.00"), D("100.00")),
        ("e", None, None),
    ]
    assert problems == [(4, "bad_quantity")]


# --- API ------------------------------------------------------------------------------------


@pytest.fixture
def tenant(make_tenant, db):
    t = make_tenant("a")
    common = {"restaurant_id": t.restaurant.id, "color": WineColor.white}
    t.colin = Wine(producer="דומיין דה פוטייר", name="לה קולאן", **common)
    t.branco = Wine(producer="קינטה דה סאייש", name="בראנקו רזרבה", **common)
    db.add_all([t.colin, t.branco])
    db.flush()
    db.add(
        MenuListing(
            restaurant_id=t.restaurant.id, wine_id=t.colin.id, section="לבנים",
            bottle_price=D(210), glass_price=D(52),
        )
    )  # fmt: skip
    db.flush()
    return t


@pytest.fixture
def call(client, tenant):
    login(client, tenant.sommelier.email)
    return lambda method, path, body=None: client.request(
        method, f"/api{path}", json=body, headers=csrf_headers(client)
    )


@pytest.fixture
def send(client, call):
    def go(step, data=SAMPLE, **options):
        return client.post(
            f"/api/sales/import{step}",
            files={"file": ("pos.csv", data)},
            data={"options": json.dumps(options)},
            headers=csrf_headers(client),
        )

    return go


def test_everyone_sees_how_many_bottles_there_are(call, client, tenant, move, make_tenant):
    move(tenant.colin, 12, days_ago=3)
    call("POST", "/stock/count", {"lines": [{"wine_id": str(tenant.branco.id), "bottles": "2"}]})
    login(client, tenant.staff.email)
    levels = {x["wine_id"]: x for x in call("GET", "/stock").json()}
    assert set(levels) == {str(tenant.colin.id), str(tenant.branco.id)}
    assert D(levels[str(tenant.colin.id)]["bottles"]) == 12
    assert levels[str(tenant.colin.id)]["counted_on"] is None
    assert levels[str(tenant.branco.id)]["counted_on"] is not None
    count = {"lines": [{"wine_id": str(tenant.colin.id), "bottles": "1"}]}
    assert call("POST", "/stock/count", count).status_code == 403
    login(client, make_tenant("b").owner.email)
    assert call("GET", "/stock").json() == []


@pytest.fixture
def figures(call):
    def get(wine, days=30):
        found = call("GET", f"/sales/dashboard?days={days}").json()["wines"]
        return next(f for f in found if f["wine_id"] == str(wine.id))

    return get


@pytest.fixture
def move(db, tenant):
    """Arrange a stock movement some days ago."""

    def add(wine, quantity, kind=MovementType.received, days_ago=0):
        db.add(
            StockMovement(
                restaurant_id=tenant.restaurant.id, wine_id=wine.id, quantity_delta=quantity,
                movement_type=kind, moved_at=utcnow() - timedelta(days=days_ago),
            )
        )  # fmt: skip
        db.flush()

    return add


def sell(call, wine, quantity=1, unit="bottle", days_ago=0, **line):
    day = (today_local() - timedelta(days=days_ago)).isoformat()
    entry = {"wine_id": str(wine.id), "unit": unit, "quantity": quantity} | line
    return call("POST", "/sales", {"sold_on": day, "lines": [entry]})


def count(call, wine, bottles):
    r = call("POST", "/stock/count", {"lines": [{"wine_id": str(wine.id), "bottles": bottles}]})
    assert r.status_code == 204


def test_manual_sale_takes_stock_at_menu_price(call, figures, move, tenant):
    move(tenant.colin, 12, days_ago=5)
    r = sell(call, tenant.colin, 2)
    assert r.status_code == 201 and r.json()["total"] == "420.00"
    assert sell(call, tenant.colin, 5, "glass", unit_price="50").json()["total"] == "250.00"
    f = figures(tenant.colin)
    assert (D(f["bottles"]), D(f["glasses"]), f["revenue"]) == (2, 5, "670.00")
    assert D(f["stock"]) == 9  # 12 - 2 - 5 glasses of a fifth each
    assert f["last_sold_on"] == today_local().isoformat()


def test_glasses_from_a_magnum(call, figures, move, tenant, db):
    tenant.colin.bottle_size_ml = 1500
    db.flush()
    move(tenant.colin, 2, days_ago=1)
    sell(call, tenant.colin, 5, "glass")
    assert D(figures(tenant.colin)["stock"]) == D("1.5")


def test_sale_without_any_price(call, tenant, figures):
    assert sell(call, tenant.branco, 1).json()["total"] in ("0", "0.00")
    assert D(figures(tenant.branco)["bottles"]) == 1


def test_stock_is_unknown_until_counted(call, figures, tenant):
    sell(call, tenant.colin, 3)
    assert figures(tenant.colin)["stock"] is None
    count(call, tenant.colin, "7.5")
    assert D(figures(tenant.colin)["stock"]) == D("7.5")
    assert figures(tenant.colin)["counted_on"] == today_local().isoformat()
    sell(call, tenant.colin, 1)
    assert D(figures(tenant.colin)["stock"]) == D("6.5")


def test_sales_from_before_a_count_or_delivery_do_not_change_stock(call, figures, move, tenant):
    move(tenant.branco, 6, days_ago=2)
    sell(call, tenant.branco, 4, days_ago=10)
    assert D(figures(tenant.branco)["stock"]) == 6
    count(call, tenant.colin, 5)
    sell(call, tenant.colin, 2, days_ago=1)
    assert D(figures(tenant.colin)["stock"]) == 5
    assert D(figures(tenant.colin)["bottles"]) == 2


def test_deleting_a_batch_returns_its_bottles(call, figures, move, tenant, db):
    move(tenant.colin, 12, days_ago=5)
    batch = sell(call, tenant.colin, 2).json()
    assert D(figures(tenant.colin)["stock"]) == 10
    assert call("DELETE", f"/sales/batches/{batch['id']}").status_code == 204
    assert D(figures(tenant.colin)["stock"]) == 12
    assert db.scalar(select(func.count(Sale.id))) == 0
    assert call("GET", "/sales/batches").json() == []
    assert call("DELETE", f"/sales/batches/{batch['id']}").status_code == 404


def test_deleting_a_batch_does_not_change_a_later_count(call, figures, move, tenant):
    move(tenant.colin, 12, days_ago=5)
    batch = sell(call, tenant.colin, 2).json()
    count(call, tenant.colin, 9)
    call("DELETE", f"/sales/batches/{batch['id']}")
    assert D(figures(tenant.colin)["stock"]) == 9


def test_breakage(call, figures, move, tenant):
    body = {"wine_id": str(tenant.colin.id), "bottles": 1, "note": "פקק"}
    r = call("POST", "/stock/breakage", body)
    assert (r.status_code, r.json()["detail"]) == (409, "stock_unknown")
    move(tenant.colin, 3, days_ago=1)
    assert call("POST", "/stock/breakage", body).status_code == 204
    assert D(figures(tenant.colin)["stock"]) == 2
    moves = call("GET", f"/stock/{tenant.colin.id}/movements").json()
    assert [(m["movement_type"], m["reference"]) for m in moves] == [
        ("breakage", "פקק"),
        ("received", None),
    ]


def test_dashboard_figures(call, figures, move, tenant, db):
    for cost, ago in ((60, 20), (62, 5)):
        db.add(
            WineCost(
                restaurant_id=tenant.restaurant.id, wine_id=tenant.colin.id, unit_cost=D(cost),
                cost_date=today_local() - timedelta(days=ago),
            )
        )  # fmt: skip
    move(tenant.colin, 20, days_ago=60)
    move(tenant.branco, 4, days_ago=60)
    sell(call, tenant.colin, 1, days_ago=50)
    sell(call, tenant.colin, 9, days_ago=9)
    d = call("GET", "/sales/dashboard?days=30").json()
    f = figures(tenant.colin)
    assert (D(f["stock"]), f["unit_cost"], f["stock_value"]) == (10, "62.00", "620.00")
    assert f["days_left"] == 33  # 10 bottles, 9 sold in 30 days
    assert (d["data_from"], d["revenue"], D(d["stock_bottles"])) == (None, "1890.00", 14)
    assert (d["stock_value"], d["without_cost"], d["uncounted"]) == ("620.00", 1, 1)
    assert [f["wine_id"] for f in d["wines"] if f["slow"]] == [
        str(w.id) for w in (tenant.wine, tenant.branco) if figures(w)["slow"]
    ]
    assert figures(tenant.branco)["slow"] and not f["slow"]


def test_pace_uses_only_the_days_with_data(call, figures, move, tenant):
    move(tenant.colin, 20, days_ago=60)
    sell(call, tenant.colin, 10, days_ago=9)
    f = figures(tenant.colin)
    assert f["days_left"] == 10  # 10 sold in 10 days, though the period is 30
    d = call("GET", "/sales/dashboard?days=30").json()
    assert d["data_from"] == (today_local() - timedelta(days=9)).isoformat()


def test_nothing_is_slow_without_sales_or_when_it_just_arrived(call, figures, move, tenant):
    assert not figures(tenant.colin)["slow"]
    move(tenant.branco, 6)
    sell(call, tenant.colin, 1, days_ago=40)
    assert figures(tenant.colin)["slow"]
    assert not figures(tenant.branco)["slow"]


MAPPING = {"item": 1, "quantity": 2, "date": 0, "unit_price": 3, "total": 4}


def test_import(call, send, figures, tenant, db):
    columns = send("/columns").json()
    assert (columns["mapping"], columns["remembered"]) == (MAPPING, False)

    check = send("/check", mapping=MAPPING).json()
    assert (check["first_day"], check["last_day"]) == ("2026-12-01", "2026-12-03")
    assert (check["row_count"], check["already_imported"]) == (5, 0)
    assert [p["code"] for p in check["problems"]] == ["bad_date", "bad_quantity"]
    items = {i["name"]: i for i in check["items"]}
    full = items["לה קולאן דומיין דה פוטייר"]
    assert (full["wine_id"], full["unit"], full["sure"]) == (str(tenant.colin.id), "bottle", True)
    glass = items["כוס לה קולאן"]
    assert (glass["wine_id"], glass["unit"]) == (str(tenant.colin.id), "glass")
    assert items["לחם הבית"]["wine_id"] is None
    assert db.scalar(select(func.count(Sale.id))) == 0

    choices = [{k: i[k] for k in ("key", "wine_id", "unit")} for i in check["items"]]
    r = send("", mapping=MAPPING, choices=choices)
    assert r.status_code == 201
    batch = r.json()
    assert (D(batch["bottles"]), D(batch["glasses"]), batch["total"]) == (2, 5, "660.00")
    assert (batch["filename"], batch["source"]) == ("pos.csv", "pos_import")

    # The same file is refused; another file of this kind needs no choices.
    for step in ("/columns", ""):
        r = send(step, mapping=MAPPING, choices=choices)
        assert (r.status_code, r.json()["detail"]) == (409, "sales_file_exists")
    more = SAMPLE + b"\n"
    assert send("/columns", more).json()["remembered"] is True
    again = send("/check", more, mapping=MAPPING).json()
    assert again["already_imported"] == 4 and all(i["remembered"] for i in again["items"])
    assert db.scalar(select(func.count(PosItem.id))) == 4


def test_import_without_a_date_column(send):
    mapping = {"item": 1, "quantity": 2}
    r = send("/check", mapping=mapping)
    assert (r.status_code, r.json()["detail"]) == (422, "invalid_sale_date")
    check = send("/check", mapping=mapping, sold_on="2026-12-05").json()
    assert (check["first_day"], check["last_day"]) == ("2026-12-05", "2026-12-05")


def test_import_refusals(send, make_tenant, db):
    r = send("", mapping=MAPPING)
    assert (r.status_code, r.json()["detail"]) == (422, "sales_items_missing")
    items = send("/check", mapping=MAPPING).json()["items"]

    def choose(wine_id):
        return [{"key": i["key"], "unit": "bottle", "wine_id": wine_id} for i in items]

    r = send("", mapping=MAPPING, choices=choose(None))
    assert (r.status_code, r.json()["detail"]) == (422, "sales_nothing_matched")
    r = send("", mapping=MAPPING, choices=choose(str(make_tenant("b").wine.id)))
    assert (r.status_code, r.json()["detail"]) == (404, "wine_not_found")
    assert send("/check", mapping={"item": -1}).status_code == 422
    assert db.scalar(select(func.count(Sale.id))) == 0


def test_invalid_manual_sales(call, tenant, make_tenant):
    assert sell(call, tenant.colin, days_ago=-1).json()["detail"] == "invalid_sale_date"
    assert sell(call, tenant.colin, 0).status_code == 422
    assert sell(call, make_tenant("b").wine).status_code == 404


def test_other_restaurants_and_staff(client, call, move, tenant, make_tenant):
    move(tenant.colin, 5, days_ago=1)
    batch = sell(call, tenant.colin).json()
    login(client, make_tenant("b").owner.email)
    assert call("GET", "/sales/batches").json() == []
    assert call("DELETE", f"/sales/batches/{batch['id']}").status_code == 404
    assert call("GET", f"/stock/{tenant.colin.id}/movements").json() == []
    line = {"wine_id": str(tenant.colin.id), "bottles": 1}
    assert call("POST", "/stock/count", {"lines": [line]}).status_code == 404
    assert call("POST", "/stock/breakage", line).status_code == 404
    assert call("GET", "/sales/dashboard").json()["revenue"] == "0.00"
    login(client, tenant.staff.email)
    for path in ("/sales/dashboard", "/sales/batches", f"/stock/{tenant.colin.id}/movements"):
        assert call("GET", path).status_code == 403
    assert sell(call, tenant.colin).status_code == 403
