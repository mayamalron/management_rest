"""Auth dependencies. Every non-public endpoint depends on ``current_user``.

Auth is a JWT in an httpOnly cookie. CSRF protection is double-submit: on login we also set
a readable ``csrf_token`` cookie; state-changing requests must echo it in ``X-CSRF-Token``.
"""

import hmac
import uuid
from collections.abc import Callable

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.db import get_db, set_tenant
from app.core.security import ACCESS_COOKIE, CSRF_COOKIE, CSRF_HEADER, decode_access_token
from app.models import Role, User

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _unauthorized() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail="not_authenticated")


def check_csrf(request: Request) -> None:
    if request.method in SAFE_METHODS:
        return
    cookie = request.cookies.get(CSRF_COOKIE)
    header = request.headers.get(CSRF_HEADER)
    if not cookie or not header or not hmac.compare_digest(cookie, header):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="csrf_failed")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise _unauthorized()
    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise _unauthorized() from None

    user = db.get(User, user_id)
    if user is None or not user.is_active or str(user.restaurant_id) != payload["rid"]:
        raise _unauthorized()

    check_csrf(request)
    # From here on, every ORM query in this request is scoped to the user's restaurant.
    set_tenant(db, user.restaurant_id)
    return user


def require_role(*roles: Role) -> Callable[[User], User]:
    allowed = set(roles)

    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="forbidden")
        return user

    return dep


# Who may change wines, prices and suppliers. Staff can read, and mark wines sold out.
menu_editor = require_role(Role.owner, Role.sommelier)
