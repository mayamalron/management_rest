import json
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.ai.client import AIReply, get_pricing_ai
from app.ai.errors import AIError
from app.ai.schemas import PriceAdvice
from app.core.timeutil import today_local, utcnow
from app.models import (
    CompetitorPrice,
    MenuListing,
    MenuPriceHistory,
    PriceRounding,
    PriceSuggestion,
    ServingUnit,
    WineCost,
)
from app.services import pricing_math as calc
from tests.conftest import csrf_headers, login

D = Decimal


class FakeAI:
    def __init__(self, choice="target", explanation="המחיר מגיע ליעד של 60 אחוז."):
        self.answer = PriceAdvice(choice=choice, explanation=explanation)
        self.error = None
        self.facts = None

    def advise_price(self, facts):
        self.facts = json.loads(facts)
        if self.error:
            raise self.error
        return AIReply(self.answer, {"output": self.answer.model_dump()})


@pytest.fixture
def shop(client, make_tenant):
    t = make_tenant("a")
    login(client, t.owner.email)
    return t


@pytest.fixture
def ai(app):
    fake = FakeAI()
    app.dependency_overrides[get_pricing_ai] = lambda: fake
    return fake


@pytest.fixture
def no_ai(app):
    app.dependency_overrides[get_pricing_ai] = lambda: None


def add_cost(db, t, amount, days_ago=0, created=None):
    db.add(
        WineCost(
            restaurant_id=t.restaurant.id,
            wine_id=t.wine.id,
            unit_cost=D(amount),
            cost_date=today_local() - timedelta(days=days_ago),
            created_at=created or utcnow() - timedelta(days=days_ago),
        )
    )
    db.flush()


def set_prices(db, t, *prices):
    """(days ago, bottle, glass) from the oldest; the last one is the current price."""
    listing = db.scalar(select(MenuListing).where(MenuListing.wine_id == t.wine.id))
    for days_ago, bottle, glass in prices:
        listing.bottle_price = D(bottle)
        listing.glass_price = D(glass) if glass else None
        db.add(
            MenuPriceHistory(
                restaurant_id=t.restaurant.id,
                listing_id=listing.id,
                bottle_price=listing.bottle_price,
                glass_price=listing.glass_price,
                changed_at=utcnow() - timedelta(days=days_ago),
            )
        )
    db.flush()


def add_competitor(db, t, name, price, days_ago=1, unit=ServingUnit.bottle):
    db.add(
        CompetitorPrice(
            restaurant_id=t.restaurant.id,
            competitor_name=name,
            wine_id=t.wine.id,
            price=D(price),
            unit=unit,
            observed_on=today_local() - timedelta(days=days_ago),
        )
    )
    db.flush()


def row(client):
    return client.get("/api/pricing").json()["wines"][0]


def post(client, url, body):
    return client.post(url, json=body, headers=csrf_headers(client))


# --- Arithmetic ------------------------------------------------------------------------------


def test_margin_takes_vat_off_the_price():
    # 236 with VAT is 200 without, and 200 - 80 is 60% of 200.
    assert calc.margin(D(236), D(80)) == 60
    assert calc.markup_shown(D(236), D(80)) == D("3.0")
    assert calc.price_for_margin(D(80), D(60)) == 236
    assert calc.markup_shown(D(236), D(0)) is None


@pytest.mark.parametrize(
    ("rounding", "price", "nearest", "up"),
    [
        (PriceRounding.nearest_1, "236.40", 236, 237),
        (PriceRounding.nearest_5, "236", 235, 240),
        (PriceRounding.nearest_5, "240", 240, 240),
        (PriceRounding.nearest_10, "234", 230, 240),
        (PriceRounding.ending_9, "236", 239, 239),
        (PriceRounding.ending_9, "240", 239, 249),
        (PriceRounding.ending_9, "2", 9, 9),
        (PriceRounding.nearest_5, "1", 5, 5),
    ],
)
def test_menu_rounding(rounding, price, nearest, up):
    assert calc.menu_round(D(price), rounding) == nearest
    assert calc.menu_round(D(price), rounding, up=True) == up


def test_glass_cost_follows_the_bottle_size():
    assert calc.cost_of(ServingUnit.glass, D(100), 750) == 20
    assert calc.cost_of(ServingUnit.glass, D(100), 1500) == 10


# --- Figures and flags -----------------------------------------------------------------------


def test_figures_for_bottle_and_glass(client, db, shop):
    add_cost(db, shop, 80)
    set_prices(db, shop, (0, 236, 59))
    wine = row(client)
    assert wine["unit_cost"] == "80.00"
    assert wine["bottle"]["markup"] == "3.0" and wine["bottle"]["margin_percent"] == "60.0"
    assert wine["glass"]["cost"] == "16.00" and wine["glass"]["margin_percent"] == "68.0"
    assert wine["bottle"]["flags"] == [] and wine["glass"]["flags"] == []


def test_low_margin_and_no_cost(client, db, shop):
    assert row(client)["bottle"]["margin_percent"] is None
    assert row(client)["bottle"]["flags"] == []
    add_cost(db, shop, 90)  # 250 is only 2.8 times that
    assert row(client)["bottle"]["flags"] == ["low_margin"]


def test_cost_up_since_the_price_was_set(client, db, shop):
    add_cost(db, shop, 50, days_ago=30)
    set_prices(db, shop, (20, 250, None))
    assert row(client)["bottle"]["flags"] == []
    add_cost(db, shop, 60, days_ago=5)
    figures = row(client)["bottle"]
    assert figures["flags"] == ["cost_up"] and figures["cost_when_priced"] == "50.00"
    # Adding a glass price doesn't mean the bottle price was looked at.
    set_prices(db, shop, (3, 250, 60))
    assert row(client)["bottle"]["flags"] == ["cost_up"]
    assert row(client)["glass"]["flags"] == []
    set_prices(db, shop, (1, 270, 60))
    assert row(client)["bottle"]["flags"] == []


def test_an_old_invoice_entered_late_is_not_a_rise(client, db, shop):
    add_cost(db, shop, 50, days_ago=30)
    set_prices(db, shop, (20, 250, None))
    add_cost(db, shop, 70, days_ago=60, created=utcnow())
    assert row(client)["unit_cost"] == "50.00"
    assert row(client)["bottle"]["flags"] == []


def test_competitor_median_uses_the_latest_price_of_each(client, db, shop):
    add_competitor(db, shop, "א", 900, days_ago=90)
    add_competitor(db, shop, "א ", 180, days_ago=2)
    add_competitor(db, shop, "ב", 200)
    add_competitor(db, shop, "ג", 210)
    add_competitor(db, shop, "ישן", 10, days_ago=400)
    add_competitor(db, shop, "ג", 50, unit=ServingUnit.glass)
    figures = row(client)["bottle"]
    assert (figures["competitor_median"], figures["competitor_count"]) == ("200.00", 3)
    assert figures["competitor_gap_percent"] == "25.0" and figures["flags"] == ["above_market"]


def test_settings(client, shop):
    first = client.get("/api/pricing").json()["settings"]
    assert first["target_margin_percent"] == "60" and first["rounding"] == "nearest_5"
    body = {"target_margin_percent": "65.5", "competitor_gap_percent": 10, "rounding": "ending_9"}
    for _ in range(2):  # creates, then updates
        url = "/api/pricing/settings"
        assert client.put(url, json=body, headers=csrf_headers(client)).status_code == 200
    assert client.get("/api/pricing").json()["settings"] == body
    bad = body | {"target_margin_percent": "100"}
    assert client.put(url, json=bad, headers=csrf_headers(client)).status_code == 422


# --- One wine --------------------------------------------------------------------------------


def test_cost_by_hand_keeps_history(client, db, shop, no_ai):
    url = f"/api/pricing/wines/{shop.wine.id}/costs"
    assert post(client, url, {"unit_cost": "70"}).status_code == 201
    db.execute(  # the test runs in one transaction, where now() stands still
        WineCost.__table__.update().values(created_at=utcnow() - timedelta(hours=1))
    )
    body = post(client, url, {"unit_cost": "80"}).json()
    assert body["figures"]["unit_cost"] == "80.00"
    assert [c["unit_cost"] for c in body["costs"]] == ["80.00", "70.00"]
    assert post(client, url, {"unit_cost": "0"}).status_code == 422


def test_options(client, db, shop, no_ai):
    url = f"/api/pricing/wines/{shop.wine.id}"
    assert [o["kind"] for o in client.get(url).json()["bottle"]["options"]] == ["keep"]
    add_cost(db, shop, 80)
    add_competitor(db, shop, "א", 300)
    body = client.get(url).json()
    options = {o["kind"]: o["price"] for o in body["bottle"]["options"]}
    assert options == {"keep": "250.00", "target": "240.00", "market": "300.00", "middle": "270.00"}
    assert body["ai_available"] is False
    # The target price really reaches the target.
    assert D(body["bottle"]["options"][1]["margin_percent"]) >= 60
    # A glass that isn't on the menu gets a price to start from.
    assert [o["kind"] for o in body["glass"]["options"]] == ["target"]


# --- The AI ----------------------------------------------------------------------------------


def test_suggestion(client, db, shop, ai):
    add_cost(db, shop, 80)
    add_competitor(db, shop, "מסעדה סודית", 300)
    url = f"/api/pricing/wines/{shop.wine.id}"
    body = post(client, f"{url}/suggest", {"unit": "bottle"}).json()
    assert body["bottle"]["suggestion"]["price"] == "240.00"
    assert body["bottle"]["suggestion"]["outdated"] is False
    assert body["glass"]["suggestion"] is None
    assert ai.facts["cost"] == "80.00" and ai.facts["bottles_sold_90_days"] is None
    assert "מסעדה סודית" not in json.dumps(ai.facts, ensure_ascii=False)
    saved = db.scalars(select(PriceSuggestion)).one()
    assert saved.facts == ai.facts and saved.raw["output"]["choice"] == "target"
    # It changes no price.
    listing = db.scalar(select(MenuListing).where(MenuListing.wine_id == shop.wine.id))
    assert listing.bottle_price == 250
    add_cost(db, shop, 100)
    assert client.get(url).json()["bottle"]["suggestion"]["outdated"] is True


@pytest.mark.parametrize(
    ("choice", "explanation"),
    [
        ("market", "כמו אצל אחרים"),  # not one of the options
        ("target", "כדאי להעלות ל-277 שקלים"),  # a number of its own
        ("target", "  "),
    ],
)
def test_bad_advice_is_rejected(client, db, shop, ai, choice, explanation):
    add_cost(db, shop, 80)
    ai.answer = PriceAdvice(choice=choice, explanation=explanation)
    r = post(client, f"/api/pricing/wines/{shop.wine.id}/suggest", {"unit": "bottle"})
    assert (r.status_code, r.json()["detail"]) == (502, "pricing_ai_bad_output")
    assert db.scalar(select(PriceSuggestion)) is None


def test_ai_errors(client, db, shop, ai, app):
    url = f"/api/pricing/wines/{shop.wine.id}/suggest"
    r = post(client, url, {"unit": "bottle"})
    assert (r.status_code, r.json()["detail"]) == (409, "pricing_no_data")
    add_cost(db, shop, 80)
    ai.error = AIError("ai_unavailable")
    assert post(client, url, {"unit": "bottle"}).json()["detail"] == "ai_unavailable"
    app.dependency_overrides[get_pricing_ai] = lambda: None
    r = post(client, url, {"unit": "bottle"})
    assert (r.status_code, r.json()["detail"]) == (409, "pricing_ai_not_configured")


# --- Competitor prices -----------------------------------------------------------------------


def competitor(**changes):
    return {
        "competitor_name": "מסעדה",
        "wine_text": "שאבלי",
        "price": "190",
        "unit": "bottle",
        "observed_on": str(today_local()),
    } | changes


def test_competitor_prices(client, shop):
    url = "/api/competitor-prices"
    made = post(client, url, competitor()).json()
    assert row(client)["bottle"]["competitor_count"] == 0
    linked = competitor(wine_id=str(shop.wine.id))
    r = client.put(f"{url}/{made['id']}", json=linked, headers=csrf_headers(client))
    assert r.json()["wine_id"] == str(shop.wine.id)
    assert row(client)["bottle"]["competitor_median"] == "190.00"
    assert client.delete(f"{url}/{made['id']}", headers=csrf_headers(client)).status_code == 204
    assert client.get(url).json() == []
    tomorrow = str(today_local() + timedelta(days=1))
    for bad in ({"observed_on": tomorrow}, {"wine_text": " "}, {"price": "0"}):
        assert post(client, url, competitor(**bad)).status_code == 422


def upload(client, step, text, options=None):
    data = {"options": json.dumps(options)} if options else None
    return client.post(
        f"/api/competitor-prices/import{step}",
        files={"file": ("p.csv", text.encode())},
        data=data,
        headers=csrf_headers(client),
    )


FILE = """מסעדה,שם היין,מחיר,יחידה,תאריך
אלף,Producer a Cuvée 2020,₪220,בקבוק,01/12/2026
בית,Producer a Cuvée 2020,48,כוס,02/12/2026
בית,יין לא מוכר,150,בקבוק,02/12/2026
בית,יין אחר,אין,בקבוק,02/12/2026
,יין אחר,100,בקבוק,02/12/2026
"""


def test_import(client, db, shop):
    mapping = upload(client, "/columns", FILE).json()["mapping"]
    assert mapping == {
        "competitor": 0, "wine": 1, "price": 2, "unit": 3, "date": 4, "source": None,
    }  # fmt: skip
    check = upload(client, "/check", FILE, {"mapping": mapping}).json()
    assert [p["code"] for p in check["problems"]] == ["bad_price", "no_competitor"]
    known, unknown = check["items"]
    assert known["wine_id"] == str(shop.wine.id) and known["sure"] and known["count"] == 2
    assert unknown["wine_id"] is None
    choices = [{"key": i["key"], "wine_id": i["wine_id"]} for i in check["items"]]
    options = {"mapping": mapping, "choices": choices}
    assert upload(client, "", FILE, {"mapping": mapping}).status_code == 422  # nothing chosen
    assert upload(client, "", FILE, options).json() == {"added": 3, "already_there": 0}
    assert upload(client, "", FILE, options).json() == {"added": 0, "already_there": 3}
    wine = row(client)
    assert wine["bottle"]["competitor_median"] == "220.00"
    assert wine["glass"]["competitor_median"] == "48.00"


# --- Access ----------------------------------------------------------------------------------


def test_not_for_staff_or_other_restaurants(client, db, make_tenant, no_ai):
    a, b = make_tenant("a"), make_tenant("b")
    add_cost(db, b, 80)
    add_competitor(db, b, "א", 300)
    theirs = db.scalar(select(CompetitorPrice))
    login(client, a.staff.email)
    for url in ("/api/pricing", f"/api/pricing/wines/{a.wine.id}", "/api/competitor-prices"):
        assert client.get(url).status_code == 403
    login(client, a.owner.email)
    assert [w["wine_id"] for w in client.get("/api/pricing").json()["wines"]] == [str(a.wine.id)]
    assert client.get("/api/competitor-prices").json() == []
    assert client.get(f"/api/pricing/wines/{b.wine.id}").status_code == 404
    url = f"/api/pricing/wines/{b.wine.id}"
    assert post(client, f"{url}/costs", {"unit_cost": "5"}).status_code == 404
    assert post(client, f"{url}/suggest", {"unit": "bottle"}).status_code == 404
    linked = competitor(wine_id=str(b.wine.id))
    assert post(client, "/api/competitor-prices", linked).status_code == 404
    url = f"/api/competitor-prices/{theirs.id}"
    assert client.delete(url, headers=csrf_headers(client)).status_code == 404
