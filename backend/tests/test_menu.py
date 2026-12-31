import io
import re
from datetime import timedelta
from decimal import Decimal

import pytest
from pypdf import PdfReader
from sqlalchemy import select, update

from app.core.storage import LocalStorage
from app.core.timeutil import utcnow
from app.models import GeneratedMenu, MenuListing, MenuSettings, PageFormat, Wine, WineColor
from app.pdf.render import RenderedPdf, RenderError, render_pdf
from app.services.menu_document import Group, Menu, Row, Section, build_menu, render_html
from tests.conftest import csrf_headers, login


@pytest.fixture
def tenant(make_tenant):
    return make_tenant("a")


@pytest.fixture
def add_wine(db, tenant):
    def add(name, section="אדומים", color=WineColor.red, order=0, listing=None, **fields) -> str:
        wine = Wine(
            restaurant_id=tenant.restaurant.id, producer="יקב", name=name, color=color, **fields
        )
        db.add(wine)
        db.flush()
        m = MenuListing(
            restaurant_id=wine.restaurant_id,
            wine_id=wine.id,
            section=section,
            display_order=order,
            **{"bottle_price": Decimal(210), **(listing or {})},
        )
        db.add(m)
        db.flush()
        return str(m.id)

    return add


@pytest.fixture
def call(client, tenant):
    login(client, tenant.sommelier.email)
    return lambda method, path, body=None: client.request(
        method, f"/api/menu{path}", json=body, headers=csrf_headers(client)
    )


@pytest.fixture
def fake_pdf(monkeypatch):
    monkeypatch.setattr("app.api.menu.render_pdf", lambda html: RenderedPdf(b"%PDF-fake", 4))


SETTINGS = {"title": "תפריט", "page_format": "a4"}


def _names(menu: dict) -> dict:
    return {s["name"]: [w["name"] for w in s["wines"]] for s in menu["sections"]}


# --- What is printed ---------------------------------------------------------------------


def test_rows_are_written_as_on_the_printed_menu(db, tenant, add_wine):
    db.execute(update(MenuListing).values(is_active=False))
    add_wine(
        "קווה ג'ורג'",
        vintage=2021,
        region="שינו, עמק הלואר",
        grapes="סירה, גרנאש",
        country="צרפת",
        order=1,
        listing={"bottle_price": Decimal("62.50"), "glass_price": Decimal(18)},
    )
    add_wine("בלי אזור", country="צרפת", bottle_size_ml=1500, order=2)
    add_wine("אזל", order=3, listing={"sold_out": True, "sold_out_at": utcnow()})
    add_wine("בארכיון", order=4, archived_at=utcnow())
    add_wine("ירד מהתפריט", order=5, listing={"is_active": False})

    settings = MenuSettings(title="t", page_format=PageFormat.a4, sections=[])
    (section,) = build_menu(db, settings).sections
    assert section.groups == [
        Group(
            None,
            [
                Row(
                    ["קווה ג׳ורג׳ 2021", "יקב", "סירה", "גרנאש", "שינו", "עמק הלואר"],
                    "62.50",
                    "18",
                ),
                Row(["בלי אזור", "יקב", "מגנום", "צרפת"], "210", None),
            ],
        )
    ]


def test_country_headings_group_wines_and_skip_sold_out_countries(db, tenant, add_wine):
    db.execute(update(MenuListing).values(is_active=False))
    for i, (name, country) in enumerate([("א", "צרפת"), ("ב", "ספרד"), ("ג", "צרפת"), ("ד", None)]):
        add_wine(name, country=country, order=i, listing={"sold_out": name == "ב"})
    settings = MenuSettings(
        title="t", page_format=PageFormat.a4, sections=[{"name": "אדומים", "by_country": True}]
    )
    (section,) = build_menu(db, settings).sections
    assert [(g.country, [r.parts[0] for r in g.wines]) for g in section.groups] == [
        (None, ["ד"]),
        ("צרפת", ["א", "ג"]),
    ]


def test_menu_text_is_escaped(db, tenant):
    evil = "<script>alert(1)</script>"
    menu = Menu(evil, [Section(evil, [Group(evil, [Row([evil, "x"], "1", None)])])])
    html = render_html(
        menu, MenuSettings(title="t", page_format=PageFormat.a4, sections=[]), preview=True
    )
    assert evil not in html and "&lt;script&gt;" in html


# --- Layout, with the real browser -------------------------------------------------------


def _render(fmt: PageFormat, wines: int, sections: int = 1, **size) -> PdfReader:
    rows = [Row([f"wine{i:03}", "יקב", "אזור"], str(100 + i), None) for i in range(wines)]
    per = wines // sections
    menu = Menu(
        "Title",
        [
            Section(f"Section{s}", [Group(f"Land{s}", rows[s * per : (s + 1) * per])])
            for s in range(sections)
        ],
    )
    settings = MenuSettings(title="Title", page_format=fmt, sections=[], **size)
    pdf = render_pdf(render_html(menu, settings, preview=False))
    reader = PdfReader(io.BytesIO(pdf.data))
    per_sheet = 2 if fmt == PageFormat.booklet_a4 else 1
    assert len(reader.pages) * per_sheet == pdf.page_count
    return reader


def _mm(page) -> tuple[int, int]:
    return tuple(round(float(x) / 72 * 25.4) for x in (page.mediabox.width, page.mediabox.height))


def _wines_on(page) -> list[str]:
    return re.findall(r"wine\d{3}", page.extract_text())


def test_booklet_is_in_fold_order_and_prints_every_wine_once():
    reader = _render(PageFormat.booklet_a5, 75, sections=3)
    assert {_mm(p) for p in reader.pages} == {(148, 210)}
    back, cover, first, second = reader.pages  # outside of the sheet, then the inside
    assert "Title" in cover.extract_text() and not _wines_on(cover)
    printed = _wines_on(first) + _wines_on(second) + _wines_on(back)
    assert printed == [f"wine{i:03}" for i in range(75)]


def test_long_booklet_grows_by_four_pages_and_repeats_the_country():
    reader = _render(PageFormat.booklet_a4, 200)
    assert _mm(reader.pages[0]) == (297, 210) and len(reader.pages) == 4
    assert sorted(w for p in reader.pages for w in _wines_on(p)) == [
        f"wine{i:03}" for i in range(200)
    ]
    assert sum(p.extract_text().count("Land0") for p in reader.pages) >= 4


@pytest.mark.parametrize("wines", [8, 40, 110, 160])
def test_booklet_has_no_empty_pages(wines):
    pages = _render(PageFormat.booklet_a5, wines, sections=4).pages
    assert len(pages) % 4 == 0
    assert all(_wines_on(p) or "Title" in p.extract_text() for p in pages)


def test_headings_are_never_left_alone_at_the_bottom():
    for page in _render(PageFormat.a4, 66, sections=22).pages:
        text = page.extract_text()
        for s in re.findall(r"Section(\d+)", text):
            assert f"wine{int(s) * 3:03}" in text


def test_custom_size():
    reader = _render(PageFormat.custom, 5, width_mm=120, height_mm=250)
    assert [_mm(p) for p in reader.pages] == [(120, 250)] * 2


def test_broken_document_raises(monkeypatch):
    monkeypatch.setattr("app.pdf.render.TIMEOUT_MS", 300)
    with pytest.raises(RenderError):
        render_pdf("<p>no script, so never ready</p>")


# --- API ---------------------------------------------------------------------------------


def test_default_menu(call, add_wine):
    add_wine("לבן", section="לבנים", color=WineColor.white)
    add_wine("אזל", order=9, listing={"sold_out": True})
    menu = call("GET", "").json()
    assert menu["settings"] == {
        "title": "תפריט היין",
        "page_format": "booklet_a5",
        "width_mm": None,
        "height_mm": None,
    }
    assert _names(menu) == {"לבנים": ["לבן"], "אדומים": ["Cuvée", "אזל"]}
    assert list(_names(menu)) == ["לבנים", "אדומים"]
    assert menu["sections"][1]["wines"][1]["sold_out"] is True
    assert (menu["history"], menu["up_to_date"]) == ([], False)


def test_change_settings(call):
    custom = {"title": " חורף ", "page_format": "custom", "width_mm": 120, "height_mm": 300}
    assert call("PUT", "/settings", custom).json() == custom | {"title": "חורף"}
    # Going back to a fixed size drops the custom one.
    assert call("PUT", "/settings", custom | {"page_format": "a4"}).json()["width_mm"] is None
    assert call("GET", "").json()["settings"]["page_format"] == "a4"


@pytest.mark.parametrize(
    "bad",
    [
        {"title": " "},
        {"page_format": "a3"},
        {"page_format": "custom"},
        {"page_format": "custom", "width_mm": 50, "height_mm": 300},
    ],
)
def test_bad_settings_rejected(call, bad):
    assert call("PUT", "/settings", SETTINGS | bad).status_code == 422


def test_reorder_sections_and_wines(call, client, add_wine):
    white = add_wine("לבן", section="לבנים", color=WineColor.white)
    second = add_wine("שני", order=5)
    first = call("GET", "").json()["sections"][1]["wines"][0]["listing_id"]
    order = [
        {"name": "אדומים", "by_country": True, "listing_ids": [second, first]},
        {"name": "לבנים", "by_country": False, "listing_ids": [white]},
    ]
    assert call("PUT", "/order", {"sections": order}).status_code == 204
    menu = call("GET", "").json()
    assert list(_names(menu).items()) == [("אדומים", ["שני", "Cuvée"]), ("לבנים", ["לבן"])]
    assert [s["by_country"] for s in menu["sections"]] == [True, False]

    # Missing a wine, moving it between sections or repeating it changes nothing.
    r = call("PUT", "/order", {"sections": order[:1]})
    assert (r.status_code, r.json()["detail"]) == (409, "menu_changed")
    moved = [order[0] | {"listing_ids": [second, white]}, order[1] | {"listing_ids": [first]}]
    assert call("PUT", "/order", {"sections": moved}).status_code == 409
    assert call("PUT", "/order", {"sections": [order[0], order[0]]}).status_code == 422
    assert _names(call("GET", "").json()) == _names(menu)


def test_preview_is_sandboxed_html(call):
    r = call("GET", "/preview")
    assert r.status_code == 200 and "Cuvée" in r.text
    assert r.headers["content-security-policy"].startswith("sandbox allow-scripts;")
    assert "http://" not in r.text.replace("http://www.w3.org/", "") and "https://" not in r.text


def test_generate_download_and_history(call, db, fake_pdf):
    created = call("POST", "/pdfs")
    assert created.status_code == 201
    first = created.json()
    assert (first["page_count"], first["wine_count"]) == (4, 1)
    file = call("GET", f"/pdfs/{first['id']}/file")
    assert (file.content, file.headers["content-type"]) == (b"%PDF-fake", "application/pdf")
    assert re.search(r'filename="menu-\d\d-\d\d-\d{4}\.pdf"', file.headers["content-disposition"])
    assert call("GET", "").json()["up_to_date"] is True

    # A price change makes it out of date, until a new one is produced.
    db.execute(update(MenuListing).values(bottle_price=Decimal(260)))
    assert call("GET", "").json()["up_to_date"] is False
    db.execute(update(GeneratedMenu).values(created_at=utcnow() - timedelta(days=1)))
    second = call("POST", "/pdfs").json()
    menu = call("GET", "").json()
    assert [m["id"] for m in menu["history"]] == [second["id"], first["id"]]
    assert menu["up_to_date"] is True


def test_generate_failures_leave_no_history(call, db, monkeypatch):
    def broken(html):
        raise RenderError

    monkeypatch.setattr("app.api.menu.render_pdf", broken)
    r = call("POST", "/pdfs")
    assert (r.status_code, r.json()["detail"]) == (500, "menu_render_failed")
    db.execute(update(MenuListing).values(sold_out=True))
    r = call("POST", "/pdfs")
    assert (r.status_code, r.json()["detail"]) == (409, "menu_empty")
    assert db.scalar(select(GeneratedMenu)) is None


def test_staff_can_view_but_not_change(client, call, tenant, fake_pdf):
    generated = call("POST", "/pdfs").json()["id"]
    login(client, tenant.staff.email)
    for path in ("", "/preview", f"/pdfs/{generated}/file"):
        assert call("GET", path).status_code == 200
    order = [{"name": "אדומים", "by_country": True, "listing_ids": []}]
    assert call("PUT", "/settings", SETTINGS).status_code == 403
    assert call("PUT", "/order", {"sections": order}).status_code == 403
    assert call("POST", "/pdfs").status_code == 403


def test_other_restaurants_are_invisible(client, call, make_tenant, fake_pdf):
    call("PUT", "/settings", SETTINGS)
    generated = call("POST", "/pdfs").json()["id"]
    login(client, make_tenant("b").owner.email)
    menu = call("GET", "").json()
    assert menu["settings"]["title"] == "תפריט היין" and menu["history"] == []
    assert "Producer a" not in call("GET", "/preview").text
    r = call("GET", f"/pdfs/{generated}/file")
    assert (r.status_code, r.json()["detail"]) == (404, "menu_file_not_found")


def test_requires_login(client):
    for path in ("", "/preview"):
        assert client.get(f"/api/menu{path}").status_code == 401


def test_storage_stays_inside_its_folder(tmp_path):
    with pytest.raises(ValueError):
        LocalStorage(tmp_path / "root").save("../outside.pdf", b"x")
