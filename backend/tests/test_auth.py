from datetime import timedelta

import jwt

from app.core.config import get_settings
from app.core.login_limit import LoginLimit
from app.core.security import ACCESS_COOKIE, CSRF_HEADER
from app.core.timeutil import utcnow
from app.set_password import change_user
from tests.conftest import csrf_headers, login


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_login_sets_cookies_and_me_works(client, make_tenant):
    t = make_tenant("a")
    r = login(client, t.owner.email)
    assert r.status_code == 200
    assert r.json()["role"] == "owner"
    assert r.json()["restaurant"]["name"] == t.restaurant.name
    set_cookie = r.headers.get_list("set-cookie")
    access = next(c for c in set_cookie if c.startswith(f"{ACCESS_COOKIE}="))
    assert "HttpOnly" in access and "SameSite=lax" in access

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == t.owner.email


def test_login_is_case_insensitive(client, make_tenant):
    t = make_tenant("a")
    assert login(client, t.owner.email.upper()).status_code == 200


def test_wrong_password_rejected(client, make_tenant):
    t = make_tenant("a")
    r = login(client, t.owner.email, "wrong")
    assert r.status_code == 401
    assert ACCESS_COOKIE not in client.cookies


def test_unknown_email_rejected(client):
    assert login(client, "nobody@example.com").status_code == 401


def test_inactive_user_rejected(client, db, make_tenant):
    t = make_tenant("a")
    t.owner.is_active = False
    db.flush()
    assert login(client, t.owner.email).status_code == 401


def test_me_requires_auth(client):
    assert client.get("/api/auth/me").status_code == 401


def test_tampered_token_rejected(client, make_tenant):
    t = make_tenant("a")
    login(client, t.owner.email)
    token = client.cookies.get(ACCESS_COOKIE)
    # Not the last character: some of its bits are padding, so changing it may change nothing.
    changed = token[:-10] + ("A" if token[-10] != "A" else "B") + token[-9:]
    client.cookies.clear()  # or the valid cookie would be sent as well
    client.cookies.set(ACCESS_COOKIE, changed)
    assert client.get("/api/auth/me").status_code == 401


def test_expired_token_rejected(client, make_tenant):
    t = make_tenant("a")
    s = get_settings()
    past = utcnow() - timedelta(hours=1)
    token = jwt.encode(
        {
            "sub": str(t.owner.id),
            "rid": str(t.restaurant.id),
            "role": "owner",
            "iat": past - timedelta(hours=1),
            "exp": past,
        },
        s.jwt_secret,
        algorithm=s.jwt_algorithm,
    )
    client.cookies.set(ACCESS_COOKIE, token)
    assert client.get("/api/auth/me").status_code == 401


def test_token_with_wrong_restaurant_rejected(client, make_tenant):
    a, b = make_tenant("a"), make_tenant("b")
    s = get_settings()
    token = jwt.encode(
        {
            "sub": str(a.owner.id),
            "rid": str(b.restaurant.id),
            "role": "owner",
            "exp": utcnow() + timedelta(hours=1),
        },
        s.jwt_secret,
        algorithm=s.jwt_algorithm,
    )
    client.cookies.set(ACCESS_COOKIE, token)
    assert client.get("/api/auth/me").status_code == 401


def test_logout_clears_session(client, make_tenant):
    t = make_tenant("a")
    login(client, t.owner.email)
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_state_changing_request_requires_csrf(client, make_tenant):
    t = make_tenant("a")
    login(client, t.owner.email)
    assert client.post("/api/_test/echo").status_code == 403
    assert client.post("/api/_test/echo", headers={CSRF_HEADER: "forged"}).status_code == 403
    ok = client.post("/api/_test/echo", headers=csrf_headers(client))
    assert ok.status_code == 200
    assert ok.json()["email"] == t.owner.email


def test_owner_only_endpoint(client, make_tenant):
    t = make_tenant("a")
    login(client, t.sommelier.email)
    assert client.get("/api/users").status_code == 403
    login(client, t.owner.email)
    r = client.get("/api/users")
    assert r.status_code == 200
    assert {u["email"] for u in r.json()} == {t.owner.email, t.sommelier.email, t.staff.email}


def test_repeated_failures_are_blocked(client, make_tenant):
    t = make_tenant("a")
    for _ in range(9):
        assert login(client, t.owner.email, "wrong").status_code == 401
    assert login(client, t.owner.email).status_code == 200  # starts the count again
    for _ in range(10):
        assert login(client, t.owner.email.upper(), "wrong").status_code == 401
    r = login(client, t.owner.email)  # even the right password has to wait
    assert (r.status_code, r.json()["detail"]) == (429, "too_many_attempts")
    assert 0 < int(r.headers["retry-after"]) <= 15 * 60 + 1
    assert login(client, t.sommelier.email).status_code == 200


def test_login_limit_ends_and_covers_many_emails():
    now = [0.0]
    limit = LoginLimit(clock=lambda: now[0])
    for i in range(50):
        limit.failed("1.1.1.1", f"{i}@example.com")
    assert limit.wait_seconds("1.1.1.1", "new@example.com") > 0
    assert limit.wait_seconds("2.2.2.2", "new@example.com") == 0
    now[0] = 15 * 60
    assert limit.wait_seconds("1.1.1.1", "new@example.com") == 0
    limit.failed("2.2.2.2", "a@example.com")
    assert len(limit.failures) == 2  # the old ones are gone


def test_set_password(client, db, make_tenant):
    t = make_tenant("a")
    old = t.owner.email
    assert "at least" in change_user(db, old, "short")
    assert "no user" in change_user(db, "nobody@example.com", "long enough password")
    assert "in use" in change_user(db, old, "long enough password", t.staff.email)
    assert change_user(db, old, "long enough password", "me@restaurant.com") is None
    assert login(client, old).status_code == 401
    assert login(client, "me@restaurant.com", "long enough password").status_code == 200
