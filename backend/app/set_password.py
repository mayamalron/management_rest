"""Change a user's password, and optionally their email:

python -m app.set_password owner@example.com --new-email someone@restaurant.com
"""

import argparse
import getpass
import sys

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import User

MIN_LENGTH = 12


def change_user(db: Session, email: str, password: str, new_email: str | None = None) -> str | None:
    """Returns what is wrong, or None when it is done."""
    if len(password) < MIN_LENGTH:
        return f"The password must have at least {MIN_LENGTH} characters."
    user = db.scalar(select(User).where(func.lower(User.email) == email.lower()))
    if user is None:
        return f"There is no user {email}."
    if new_email:
        try:
            new_email = validate_email(new_email, check_deliverability=False).normalized
        except EmailNotValidError as e:
            return str(e)
        taken = db.scalar(select(User).where(func.lower(User.email) == new_email.lower()))
        if taken is not None and taken.id != user.id:
            return f"{new_email} is already in use."
        user.email = new_email
    user.password_hash = hash_password(password)
    db.commit()
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Change a user's password")
    parser.add_argument("email")
    parser.add_argument("--new-email")
    args = parser.parse_args()
    password = getpass.getpass("New password: ")
    if password != getpass.getpass("Again: "):
        sys.exit("The passwords are different.")
    with SessionLocal() as db:
        problem = change_user(db, args.email, password, args.new_email)
    if problem:
        sys.exit(problem)
    print("Done.")


if __name__ == "__main__":
    main()
