"""Seed the restaurant from its menu: `python -m app.seed` (`--reset` wipes and recreates it,
`--add-missing` only adds wines it doesn't have yet).

Idempotent: if the owner user already exists, nothing is changed (unless --reset).
The owner's email/password come from SEED_OWNER_EMAIL / SEED_OWNER_PASSWORD.
"""

import argparse
import json
import os
import sys
import uuid
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.core.security import hash_password
from app.core.timeutil import today_local, utcnow
from app.models import (
    MenuListing,
    MovementType,
    Restaurant,
    Role,
    StockMovement,
    Supplier,
    User,
    Wine,
    WineColor,
    WineCost,
)
from app.services.menu import record_price

DATA_FILE = Path(__file__).with_name("menu.json")


def _add_wine(db: Session, rid: uuid.UUID, w: dict, order: int, suppliers: list[Supplier]) -> None:
    now = utcnow()
    wine = Wine(
        restaurant_id=rid,
        producer=w["producer"],
        name=w["name"],
        vintage=w.get("vintage"),
        color=WineColor(w["color"]),
        country=w.get("country"),
        region=w.get("region"),
        grapes=w.get("grapes"),
        bottle_size_ml=w.get("bottle_size_ml", 750),
    )
    db.add(wine)
    db.flush()

    # Cost, supplier and stock are optional: a printed menu doesn't include them.
    if w.get("cost") is not None:
        supplier_index = w.get("supplier")
        db.add(
            WineCost(
                restaurant_id=rid,
                wine_id=wine.id,
                supplier_id=suppliers[supplier_index].id if supplier_index is not None else None,
                unit_cost=Decimal(str(w["cost"])),
                cost_date=today_local(),
            )
        )
    if w.get("stock"):
        db.add(
            StockMovement(
                restaurant_id=rid,
                wine_id=wine.id,
                quantity_delta=Decimal(w["stock"]),
                movement_type=MovementType.adjustment,
                moved_at=now,
                reference="יתרת פתיחה (seed)",
            )
        )
    if w.get("bottle_price") is None:  # not on the menu until it has a price
        return

    sold_out = bool(w.get("sold_out"))
    listing = MenuListing(
        restaurant_id=rid,
        wine_id=wine.id,
        section=w["section"],
        bottle_price=Decimal(str(w["bottle_price"])),
        glass_price=Decimal(str(w["glass_price"])) if w.get("glass_price") else None,
        display_order=order,
        sold_out=sold_out,
        sold_out_at=now if sold_out else None,
    )
    db.add(listing)
    db.flush()
    record_price(db, listing)


def add_missing(db: Session, restaurant: Restaurant, data: dict) -> int:
    """Add the wines the restaurant doesn't have yet, and put its menu in the file's order.

    Wines it already has keep their details, price and status; only the section and order change.
    """
    existing: dict[tuple, Wine] = {
        (w.color, w.producer, w.name, w.vintage): w
        for w in db.scalars(select(Wine).where(Wine.restaurant_id == restaurant.id))
    }
    added = 0
    order_by_section: dict[str, int] = {}
    for w in data["wines"]:
        section = w["section"]
        order = order_by_section[section] = order_by_section.get(section, 0) + 10
        wine = existing.get((WineColor(w["color"]), w["producer"], w["name"], w.get("vintage")))
        if wine is None:
            _add_wine(db, restaurant.id, w, order, suppliers=[])
            added += 1
        elif wine.listing:
            wine.listing.section = section
            wine.listing.display_order = order
    return added


def seed(db: Session, owner_email: str, owner_password: str, data: dict) -> Restaurant:
    restaurant = Restaurant(name=data["restaurant"])
    db.add(restaurant)
    db.flush()
    rid = restaurant.id

    db.add(
        User(
            restaurant_id=rid,
            email=owner_email.lower(),
            password_hash=hash_password(owner_password),
            full_name="בעלים (דמו)",
            role=Role.owner,
        )
    )

    suppliers = [Supplier(restaurant_id=rid, **s) for s in data["suppliers"]]
    db.add_all(suppliers)
    db.flush()

    order_by_section: dict[str, int] = {}
    for w in data["wines"]:
        order = order_by_section[w["section"]] = order_by_section.get(w["section"], 0) + 10
        _add_wine(db, rid, w, order, suppliers)
    return restaurant


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true", help="delete the demo restaurant first")
    parser.add_argument(
        "--add-missing", action="store_true", help="add the menu's new wines to the restaurant"
    )
    args = parser.parse_args()

    email = os.environ.get("SEED_OWNER_EMAIL")
    password = os.environ.get("SEED_OWNER_PASSWORD")
    if not email or not password:
        print("SEED_OWNER_EMAIL and SEED_OWNER_PASSWORD must be set (see .env.example)")
        return 1
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))

    with SessionLocal() as db, db.begin():
        existing = db.scalar(select(User).where(User.email == email.lower()))
        if existing and args.add_missing:
            restaurant = db.get(Restaurant, existing.restaurant_id)
            print(f"Added {add_missing(db, restaurant, data)} wines to '{restaurant.name}'")
            return 0
        if existing and not args.reset:
            print(f"Already seeded (user {email} exists). Use --reset to recreate.")
            return 0
        if existing:
            db.delete(db.get(Restaurant, existing.restaurant_id))  # cascades to all its rows
            db.flush()
        r = seed(db, email, password, data)
        print(f"Seeded restaurant '{r.name}' with {len(data['wines'])} wines. Login: {email}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
