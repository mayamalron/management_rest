"""Checks the invoice mailbox every few minutes: `python -m app.mailbox` (`--once` checks once).

Runs in its own container. Does nothing while no mailbox is set in the settings.
"""

import logging
import sys
import time

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.storage import get_storage
from app.services import invoice_mail

EVERY = 5 * 60
AFTER_WRONG_PASSWORD = 30 * 60  # so the provider doesn't lock the account

log = logging.getLogger("app.mailbox")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    settings = get_settings()
    if not settings.invoice_mailbox_set:
        log.info("No invoice mailbox in the settings")
    while True:
        error = None
        if settings.invoice_mailbox_set:
            try:
                with SessionLocal() as db:
                    error = invoice_mail.check(db, get_storage(), settings)
                log.info("Checked the mailbox: %s", error or "ok")
            except Exception:  # for example the database is restarting: try again later
                log.exception("Checking the mailbox failed")
        if "--once" in sys.argv:
            return
        time.sleep(AFTER_WRONG_PASSWORD if error == invoice_mail.LOGIN else EVERY)


if __name__ == "__main__":
    main()
