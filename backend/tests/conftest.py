"""Test setup: a real Postgres test database, migrated with Alembic, one rolled-back
transaction per test. Each HTTP request gets its own Session (as in production)."""

import os

# Point the whole app at the test database *before* importing it.
_TEST_URL = os.environ.get("TEST_DATABASE_URL")
if not _TEST_URL:
    raise RuntimeError("TEST_DATABASE_URL must be set to run tests")
os.environ["DATABASE_URL"] = _TEST_URL

from collections.abc import Callable, Iterator  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from decimal import Decimal  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi import APIRouter, Depends  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import Connection, make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from alembic import command  # noqa: E402
from app.api.deps import current_user  # noqa: E402
from app.core import db as db_module  # noqa: E402
from app.core.login_limit import LoginLimit, get_login_limit  # noqa: E402
from app.core.security import CSRF_COOKIE, CSRF_HEADER, hash_password  # noqa: E402
from app.core.storage import LocalStorage, get_storage  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import MenuListing, Restaurant, Role, User, Wine, WineColor  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]
PASSWORD = "correct horse battery staple"
PASSWORD_HASH = hash_password(PASSWORD)  # slow by design, so computed once


def _ensure_database(url: str) -> None:
    u = make_url(url)
    admin = create_engine(u.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        exists = c.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": u.database})
        if not exists:
            c.execute(text(f'CREATE DATABASE "{u.database}"'))
    admin.dispose()


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["database_url"] = _TEST_URL
    cfg.attributes["configure_logger"] = False
    return cfg


@pytest.fixture(scope="session")
def engine():
    _ensure_database(_TEST_URL)
    cfg = alembic_config()
    # Exercise the full migration chain both ways on every test run.
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    eng = db_module.engine
    yield eng
    eng.dispose()


@pytest.fixture
def connection(engine) -> Iterator[Connection]:
    conn = engine.connect()
    trans = conn.begin()
    yield conn
    trans.rollback()
    conn.close()


def _session(conn: Connection) -> Session:
    return Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)


@pytest.fixture
def db(connection) -> Iterator[Session]:
    """Unscoped session for arranging test data."""
    s = _session(connection)
    yield s
    s.close()


@pytest.fixture
def new_session(connection) -> Callable[[], Session]:
    return lambda: _session(connection)


# A protected state-changing endpoint, used to test CSRF enforcement.
_test_router = APIRouter()


@_test_router.post("/api/_test/echo")
def _echo(user: User = Depends(current_user)) -> dict[str, str]:
    return {"email": user.email}


@pytest.fixture
def app(connection, monkeypatch, tmp_path):
    application = create_app()
    application.include_router(_test_router)

    def override_get_db() -> Iterator[Session]:
        s = _session(connection)
        try:
            yield s
        finally:
            s.close()

    application.dependency_overrides[db_module.get_db] = override_get_db
    application.dependency_overrides[get_storage] = lambda: LocalStorage(tmp_path)
    limit = LoginLimit()
    application.dependency_overrides[get_login_limit] = lambda: limit
    monkeypatch.setattr("app.main.SessionLocal", lambda: _session(connection))
    return application


@pytest.fixture
def client(app) -> TestClient:
    return TestClient(app)


@dataclass
class Tenant:
    restaurant: Restaurant
    owner: User
    sommelier: User
    staff: User
    wine: Wine


@pytest.fixture
def make_tenant(db) -> Callable[[str], Tenant]:
    def factory(slug: str) -> Tenant:
        r = Restaurant(name=f"מסעדה {slug}")
        db.add(r)
        db.flush()
        owner = User(
            restaurant_id=r.id,
            email=f"owner-{slug}@example.com",
            password_hash=PASSWORD_HASH,
            role=Role.owner,
        )
        somm = User(
            restaurant_id=r.id,
            email=f"somm-{slug}@example.com",
            password_hash=PASSWORD_HASH,
            role=Role.sommelier,
        )
        staff = User(
            restaurant_id=r.id,
            email=f"staff-{slug}@example.com",
            password_hash=PASSWORD_HASH,
            role=Role.staff,
        )
        wine = Wine(
            restaurant_id=r.id,
            producer=f"Producer {slug}",
            name="Cuvée",
            vintage=2020,
            color=WineColor.red,
        )
        db.add_all([owner, somm, staff, wine])
        db.flush()
        db.add(
            MenuListing(
                restaurant_id=r.id,
                wine_id=wine.id,
                section="אדומים",
                bottle_price=Decimal("250.00"),
            )
        )
        db.flush()
        return Tenant(r, owner, somm, staff, wine)

    return factory


def login(client: TestClient, email: str, password: str = PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def csrf_headers(client: TestClient) -> dict[str, str]:
    return {CSRF_HEADER: client.cookies.get(CSRF_COOKIE) or ""}
