import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import func, select, update

from app.ai.client import AIReply, get_invoice_ai
from app.ai.errors import AIError
from app.ai.schemas import ExtractedInvoice, MatchResult
from app.core.timeutil import utcnow
from app.models import Invoice, MenuListing, StockMovement, Supplier, Wine, WineColor, WineCost
from tests.conftest import csrf_headers, login

FIXTURES = Path(__file__).parents[1] / "fixtures"
PDF, PHOTO = "invoice_hebrew.pdf", "invoice_photo.jpg"


class FakeAI:
    """Answers with the reading stored next to each sample file."""

    def __init__(self) -> None:
        self.error: Exception | None = None
        self.changes: dict = {}
        self.media_types: list[str] = []

    def read_invoice(self, data, media_type):
        self.media_types.append(media_type)
        if self.error:
            raise self.error
        name = PDF if media_type == "application/pdf" else PHOTO
        reading = json.loads((FIXTURES / name).with_suffix(".json").read_text()) | self.changes
        return AIReply(ExtractedInvoice(**reading), {"output": reading})

    def match_wines(self, lines, wines):
        return AIReply(MatchResult(matches=[]), {})


@pytest.fixture
def ai(app):
    fake = FakeAI()
    app.dependency_overrides[get_invoice_ai] = lambda: fake
    return fake


@pytest.fixture
def tenant(make_tenant, db):
    t = make_tenant("a")
    common = {"restaurant_id": t.restaurant.id, "color": WineColor.white}
    t.colin = Wine(producer="דומיין דה פוטייר", name="לה קולאן", **common)
    t.branco = Wine(producer="קינטה דה סאייש", name="בראנקו רזרבה", **common)
    db.add_all([t.colin, t.branco])
    db.flush()
    return t


@pytest.fixture
def call(client, tenant, ai):
    login(client, tenant.sommelier.email)
    return lambda method, path="", body=None: client.request(
        method, f"/api/invoices{path}", json=body, headers=csrf_headers(client)
    )


@pytest.fixture
def upload(client, call):
    def send(name=PDF, data=None):
        data = data or (FIXTURES / name).read_bytes()
        files = {"file": (name, data, "application/octet-stream")}
        return client.post("/api/invoices", files=files, headers=csrf_headers(client))

    return send


@pytest.fixture
def read(call, upload):
    def go(name=PDF, data=None):
        r = call("POST", f"/{upload(name, data).json()['id']}/read")
        assert r.status_code == 200
        return r.json()

    return go


KEEP = {"supplier_id", "supplier_name", "invoice_number", "invoice_date", "prices_include_vat",
        "vat_rate", "subtotal_amount", "vat_amount", "total_amount"}  # fmt: skip
KEEP_LINE = {"id", "raw_text", "action", "quantity", "unit_cost", "line_total",
             "matched_wine_id", "wine"}  # fmt: skip


def as_input(invoice: dict) -> dict:
    lines = [{k: line[k] for k in KEEP_LINE} for line in invoice["lines"]]
    return {k: invoice[k] for k in KEEP} | {"lines": lines}


def _again(data: bytes) -> bytes:
    return data + b"\n"  # another file with the same content


def test_upload_shows_the_pages(call, upload):
    r = upload()
    assert r.status_code == 201
    invoice = r.json()
    assert (invoice["status"], invoice["page_count"], invoice["filename"]) == ("uploaded", 1, PDF)
    page = call("GET", f"/{invoice['id']}/pages/1")
    assert page.headers["content-type"] == "image/jpeg" and page.content[:2] == b"\xff\xd8"
    assert call("GET", f"/{invoice['id']}/pages/2").status_code == 404
    assert [i["id"] for i in call("GET").json()] == [invoice["id"]]


def test_upload_refusals(upload, monkeypatch):
    r = upload("a.pdf", b"not a pdf")
    assert (r.status_code, r.json()["detail"]) == (422, "file_type_unsupported")
    upload()
    r = upload("other-name.pdf", (FIXTURES / PDF).read_bytes())
    assert (r.status_code, r.json()["detail"]) == (409, "invoice_file_exists")
    monkeypatch.setattr("app.api.invoices.MAX_BYTES", 10)
    assert upload(PHOTO).status_code == 413


def test_reading_matches_wines_and_changes_nothing_else(read, ai, db, tenant):
    invoice = read()
    assert ai.media_types == ["application/pdf"]
    assert (invoice["status"], invoice["reading"], invoice["warnings"]) == ("extracted", False, [])
    assert (invoice["supplier"], invoice["supplier_id"]) == ("יבואני הדוגמה בע״מ", None)
    assert (invoice["invoice_date"], invoice["total_amount"]) == ("2026-12-14", "1964.70")
    lines = invoice["lines"]
    assert [x["action"] for x in lines] == ["match", "create", "match", "skip"]
    assert lines[0]["matched_wine_id"] == str(tenant.colin.id)
    assert (lines[0]["quantity"], lines[0]["net_unit_cost"]) == (12, "62.00")
    assert lines[1]["wine"]["vintage"] == 2021 and lines[1]["wine"]["bottle_size_ml"] == 750
    assert invoice["summary"] == {"bottles": 24, "new_wines": 1, "net_total": "1605.00"}
    for table in (StockMovement, WineCost, Supplier):
        assert db.scalar(select(func.count()).select_from(table)) == 0
    assert db.scalar(select(Invoice)).raw_ai_output["reading"]["output"]["invoice_number"]


def test_photo_with_vat_and_discount(read, ai):
    invoice = read(PHOTO)
    assert ai.media_types == ["image/jpeg"]
    assert invoice["warnings"] == ["has_discount"]
    assert [x["net_unit_cost"] for x in invoice["lines"]] == ["60.00", "300.00", None]


def test_known_supplier_is_recognised(read, db, tenant):
    supplier = Supplier(restaurant_id=tenant.restaurant.id, name="יבואני הדוגמה")
    db.add(supplier)
    db.flush()
    assert read()["supplier_id"] == str(supplier.id)


def test_failed_reading_can_be_repeated(call, upload, ai):
    path = f"/{upload().json()['id']}"
    ai.error = AIError("ai_unavailable")
    failed = call("POST", f"{path}/read").json()
    assert (failed["status"], failed["error"]) == ("failed", "ai_unavailable")
    ai.error = None
    done = call("POST", f"{path}/read").json()
    assert (done["status"], done["error"]) == ("extracted", None)
    r = call("POST", f"{path}/read")  # would throw away the review
    assert (r.status_code, r.json()["detail"]) == (409, "invoice_not_readable")


def test_unexpected_error_does_not_block_the_invoice(call, upload, ai):
    path = f"/{upload().json()['id']}"
    ai.error = RuntimeError("bug")
    with pytest.raises(RuntimeError):
        call("POST", f"{path}/read")
    assert call("GET", path).json()["status"] == "failed"


def test_not_an_invoice(call, upload, ai):
    ai.changes = {"document_type": "other", "lines": []}
    r = call("POST", f"/{upload().json()['id']}/read")
    assert r.json()["error"] == "not_an_invoice"


def test_only_one_reading_at_a_time(call, upload, db):
    path = f"/{upload().json()['id']}"
    db.execute(update(Invoice).values(extraction_started_at=utcnow()))
    assert call("GET", path).json()["reading"] is True
    assert call("POST", f"{path}/read").status_code == 409
    r = call("PUT", path, {"lines": []})
    assert (r.status_code, r.json()["detail"]) == (409, "invoice_being_read")
    # After a crash it can be read again.
    db.execute(update(Invoice).values(extraction_started_at=utcnow() - timedelta(hours=1)))
    assert call("POST", f"{path}/read").json()["status"] == "extracted"


def test_without_an_api_key_it_can_be_filled_by_hand(app, call, upload, tenant):
    app.dependency_overrides[get_invoice_ai] = lambda: None
    path = f"/{upload().json()['id']}"
    r = call("POST", f"{path}/read")
    assert (r.status_code, r.json()["detail"]) == (503, "ai_not_configured")
    line = {"action": "match", "matched_wine_id": str(tenant.colin.id), "quantity": 6}
    body = {"supplier_name": "ספק", "prices_include_vat": False, "lines": [line]}
    body["lines"][0]["line_total"] = "100.00"  # no unit cost: it is computed
    saved = call("PUT", path, body).json()
    assert (saved["status"], saved["lines"][0]["net_unit_cost"]) == ("reviewed", "16.67")
    assert call("POST", f"{path}/confirm").json()["status"] == "confirmed"


def test_confirm_receives_stock_and_costs(call, read, db, tenant):
    invoice = read()
    path = f"/{invoice['id']}"
    r = call("POST", f"{path}/confirm")  # a person must save the review first
    assert (r.status_code, r.json()["detail"]) == (409, "invoice_not_reviewed")
    assert call("PUT", path, as_input(invoice)).json()["status"] == "reviewed"
    done = call("POST", f"{path}/confirm").json()
    assert done["status"] == "confirmed"

    supplier = db.scalar(select(Supplier))
    assert (supplier.name, done["supplier_id"]) == ("יבואני הדוגמה בע״מ", str(supplier.id))
    new = db.scalar(select(Wine).where(Wine.vintage == 2021))
    assert (new.producer, new.color) == ("שאטו אקזמפל", "red")
    stock = db.execute(select(StockMovement.wine_id, StockMovement.quantity_delta)).all()
    assert {wine: quantity for wine, quantity in stock} == {
        tenant.colin.id: 12,
        new.id: 6,
        tenant.branco.id: 6,
    }
    costs = db.scalars(select(WineCost).order_by(WineCost.unit_cost)).all()
    assert [c.unit_cost for c in costs] == [Decimal(58), Decimal(62), Decimal("85.50")]
    assert {(c.cost_date, c.supplier_id) for c in costs} == {(date(2026, 12, 14), supplier.id)}
    # None is on the menu yet: suggest a price, 3 x cost to the nearest 5.
    assert {f["wine_id"]: f["suggested_price"] for f in done["follow_ups"]} == {
        str(tenant.colin.id): "185.00",
        str(new.id): "255.00",
        str(tenant.branco.id): "175.00",
    }

    # It can't be confirmed, changed or deleted again.
    for method, sub in (("POST", "/confirm"), ("PUT", ""), ("DELETE", "")):
        r = call(method, path + sub, as_input(done) if method == "PUT" else None)
        assert (r.status_code, r.json()["detail"]) == (409, "invoice_already_confirmed")
    assert db.scalar(select(func.count()).select_from(StockMovement)) == 3


def test_costs_exclude_vat(call, read, db):
    invoice = read(PHOTO)
    call("PUT", f"/{invoice['id']}", as_input(invoice))
    assert call("POST", f"/{invoice['id']}/confirm").status_code == 200
    assert sorted(db.scalars(select(WineCost.unit_cost))) == [Decimal(60), Decimal(300)]


def test_second_invoice_remembers_the_first(call, read, db, tenant, ai):
    """The wine a person chose for a line is chosen again, and the cost change is shown."""
    first = read()
    body = as_input(first)
    body["lines"][1] |= {"action": "match", "matched_wine_id": str(tenant.wine.id)}
    call("PUT", f"/{first['id']}", body)
    call("POST", f"/{first['id']}/confirm")

    ai.changes = {"invoice_number": "10300"}
    tenant.wine.vintage = None
    db.flush()
    second = read(data=_again((FIXTURES / PDF).read_bytes()))
    line = second["lines"][1]
    assert (line["action"], line["matched_wine_id"]) == ("match", str(tenant.wine.id))
    assert (line["match_confidence"], line["last_cost"]) == ("1.000", "85.50")


def test_same_invoice_number_is_not_received_twice(call, read):
    first = read()
    call("PUT", f"/{first['id']}", as_input(first))
    call("POST", f"/{first['id']}/confirm")
    second = read(data=_again((FIXTURES / PDF).read_bytes()))
    assert "duplicate_number" in second["warnings"]
    call("PUT", f"/{second['id']}", as_input(second))
    r = call("POST", f"/{second['id']}/confirm")
    assert (r.status_code, r.json()["detail"]) == (409, "invoice_number_exists")


def test_back_in_stock_is_suggested(call, read, db, tenant):
    listing = MenuListing(
        restaurant_id=tenant.restaurant.id, wine_id=tenant.colin.id, section="לבנים",
        bottle_price=Decimal(195), sold_out=True, sold_out_at=utcnow(),
    )  # fmt: skip
    db.add(listing)
    db.flush()
    invoice = read()
    call("PUT", f"/{invoice['id']}", as_input(invoice))
    follow_ups = call("POST", f"/{invoice['id']}/confirm").json()["follow_ups"]
    assert {
        "wine_id": str(tenant.colin.id),
        "listing_id": str(listing.id),
        "suggested_price": None,
    } in follow_ups
    assert listing.sold_out  # only suggested


def test_free_bottles_and_repeated_new_wine(call, read, db):
    invoice = read()
    body = as_input(invoice)
    new = body["lines"][1]
    body["lines"] = [new, new | {"id": None, "quantity": 1, "unit_cost": "0", "line_total": "0"}]
    saved = call("PUT", f"/{invoice['id']}", body).json()
    assert saved["summary"]["new_wines"] == 1 and saved["summary"]["bottles"] == 7
    assert call("POST", f"/{invoice['id']}/confirm").status_code == 200
    assert db.scalar(select(func.count()).select_from(Wine).where(Wine.vintage == 2021)) == 1
    assert db.scalars(select(WineCost.unit_cost)).all() == [Decimal("85.50")]


@pytest.mark.parametrize(
    ("change", "line", "code"),
    [
        ({"supplier_name": None}, {}, "invoice_incomplete"),
        ({"prices_include_vat": None}, {}, "invoice_incomplete"),
        ({"lines": []}, {}, "invoice_incomplete"),
        ({}, {"quantity": None}, "invoice_incomplete"),
        ({}, {"quantity": -2}, "invoice_incomplete"),
        ({}, {"action": "match", "matched_wine_id": None}, "invoice_incomplete"),
        ({}, {"wine": {"producer": "x", "name": "y"}}, "invoice_incomplete"),  # no color
        ({}, {"wine": {"producer": "PRODUCER A", "name": "cuvée", "vintage": 2020,
                       "color": "red"}}, "invoice_wine_exists"),
    ],
)  # fmt: skip
def test_confirm_refuses_and_changes_nothing(call, read, db, change, line, code):
    invoice = read()
    body = as_input(invoice)
    body["lines"][1] |= line
    assert call("PUT", f"/{invoice['id']}", body | change).status_code == 200
    r = call("POST", f"/{invoice['id']}/confirm")
    assert (r.status_code, r.json()["detail"]) == (409, code)
    for table in (StockMovement, WineCost, Supplier):
        assert db.scalar(select(func.count()).select_from(table)) == 0


def test_delete_before_confirming(call, upload, tmp_path):
    invoice = upload().json()
    assert len([p for p in tmp_path.rglob("*") if p.is_file()]) == 2
    assert call("DELETE", f"/{invoice['id']}").status_code == 204
    assert call("GET", f"/{invoice['id']}").status_code == 404
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]


def test_staff_and_other_restaurants_have_no_access(client, call, read, tenant, make_tenant):
    invoice = read()
    path = f"/{invoice['id']}"
    other = make_tenant("b")
    body = as_input(invoice)
    login(client, other.owner.email)
    assert call("GET").json() == []
    for method, sub in (("GET", ""), ("GET", "/pages/1"), ("POST", "/read"), ("POST", "/confirm"),
                        ("DELETE", ""), ("PUT", "")):  # fmt: skip
        r = call(method, path + sub, body if method == "PUT" else None)
        assert r.status_code == 404, (method, sub)
    login(client, tenant.staff.email)
    for p in ("", path, f"{path}/pages/1"):
        assert call("GET", p).status_code == 403


def test_corrected_fields_are_no_longer_uncertain(call, read):
    invoice = read()
    body = as_input(invoice)
    assert body["lines"][0]["wine"]["color"] == "white"
    body["lines"][0]["wine"]["color"] = "orange"
    body["lines"][2]["unit_cost"] = body["lines"][2]["line_total"] = None
    saved = call("PUT", f"/{invoice['id']}", body).json()
    assert [x["uncertain"] for x in saved["lines"]] == [[], [], ["color"], []]
    assert "missing_cost" in saved["warnings"]


def test_review_cannot_use_foreign_records(call, read, make_tenant):
    invoice = read()
    other = make_tenant("b")
    body = as_input(invoice)
    body["lines"][0]["matched_wine_id"] = str(other.wine.id)
    r = call("PUT", f"/{invoice['id']}", body)
    assert (r.status_code, r.json()["detail"]) == (404, "wine_not_found")
    body = as_input(invoice)
    body["lines"][0]["id"] = str(other.wine.id)
    assert call("PUT", f"/{invoice['id']}", body).status_code == 409


def test_login_required(client):
    assert client.get("/api/invoices").status_code == 401
