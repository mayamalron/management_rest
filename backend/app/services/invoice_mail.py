"""Takes invoices out of the mailbox suppliers send them to.

The mailbox is only read: messages are never deleted, moved or marked. Links in messages are
never opened. Every file becomes an invoice that waits for a person, like an uploaded one.
"""

import contextlib
import email
import hashlib
import imaplib
import io
import logging
import ssl
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email import policy
from email.message import EmailMessage

from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.db import set_tenant
from app.core.storage import Storage
from app.core.timeutil import utcnow
from app.models import Mailbox, MailMessage, Restaurant
from app.services import invoice_intake as intake
from app.services.invoice_files import MAX_BYTES, InvalidFile, InvoiceFile, read_file

log = logging.getLogger("app.mailbox")

FIRST_DAYS = 30  # how far back to look the first time
MAX_MESSAGE_BYTES = 50 * 1024 * 1024
MAX_FILES = 20  # per message
MIN_PHOTO_SIDE = 600  # pixels: smaller pictures are logos and signatures
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

LOGIN, UNREACHABLE = "mailbox_login", "mailbox_unreachable"


class MailboxError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def connect(settings: Settings) -> imaplib.IMAP4:
    # Without a context imaplib doesn't check the server's certificate.
    context = ssl.create_default_context()
    return imaplib.IMAP4_SSL(settings.invoice_imap_host, ssl_context=context, timeout=60)


# --- Reading one message ----------------------------------------------------------------


@dataclass
class Found:
    files: list[tuple[str | None, bytes, InvoiceFile]] = field(default_factory=list)
    problems: list[dict] = field(default_factory=list)


def _clean(text: object, length: int = 300) -> str:
    return " ".join(str(text or "").replace("\x00", "").split())[:length]


def _header(message: EmailMessage, name: str) -> str:
    try:
        return _clean(message[name])
    except Exception:  # the parser fails on some malformed headers
        return ""


def _sent_at(message: EmailMessage) -> datetime:
    now = utcnow()
    try:
        sent = message["Date"].datetime
        sent = sent if sent.tzinfo else sent.replace(tzinfo=UTC)
        return sent if now - timedelta(days=3650) < sent < now else now
    except Exception:
        return now


def _is_logo(data: bytes) -> bool:
    try:
        with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "GIF", "HEIF"]) as image:
            return min(image.size) < MIN_PHOTO_SIDE
    except Exception:
        return False


def _attachments(message: EmailMessage) -> list[tuple[str | None, bytes, bool]]:
    """(name, content, sent as an attachment), also from forwarded messages inside this one."""
    found = []
    for part in message.walk():
        if part.is_multipart():
            continue
        name = part.get_filename()
        if part.get_content_maintype() not in ("application", "image") and not name:
            continue
        data = part.get_payload(decode=True)
        if data:
            attached = part.get_content_disposition() == "attachment"
            found.append((_clean(name) or None, data, attached))
    return found


def find_invoices(message: EmailMessage) -> Found:
    found, unsupported = Found(), []
    parts = _attachments(message)
    has_pdf = any(b"%PDF-" in data[:1024] for _, data, _ in parts)
    for name, data, attached in parts:
        is_pdf = b"%PDF-" in data[:1024]
        # Beside a PDF, a picture in the text is decoration. Alone it may be a photo of an invoice.
        if not is_pdf and (_is_logo(data) or (has_pdf and not attached)):
            continue
        if len(found.files) == MAX_FILES:
            found.problems.append({"filename": None, "code": "mail_too_many_files"})
            break
        try:
            if len(data) > MAX_BYTES:
                raise InvalidFile("file_too_large")
            found.files.append((name, data, read_file(data)))
        except InvalidFile as e:
            problem = {"filename": name, "code": e.code}
            (unsupported if e.code == "file_type_unsupported" else found.problems).append(problem)
        except Exception:  # one odd file must not stop the mailbox
            log.exception("could not read an attachment")
            found.problems.append({"filename": name, "code": "file_damaged"})
    if not found.files and not found.problems:
        # Often the invoice is behind a link, which only a person should open.
        found.problems = unsupported[:MAX_FILES] or [{"filename": None, "code": "mail_no_file"}]
    return found


def take_in(db: Session, storage: Storage, mailbox: Mailbox, raw: bytes, too_large: bool) -> None:
    """Stores a message and its invoices. The caller commits."""
    digest = hashlib.sha256(raw).hexdigest()
    if db.scalar(select(MailMessage.id).where(MailMessage.content_hash == digest)):
        return
    message = email.message_from_bytes(raw, policy=policy.default)
    if too_large:
        found = Found(problems=[{"filename": None, "code": "mail_too_large"}])
    else:
        try:
            found = find_invoices(message)
        except Exception:
            log.exception("could not read a message")
            found = Found(problems=[{"filename": None, "code": "mail_unreadable"}])
    record = MailMessage(
        restaurant_id=mailbox.restaurant_id,
        content_hash=digest,
        sender=_header(message, "From"),
        subject=_header(message, "Subject"),
        sent_at=_sent_at(message),
        invoice_count=0,
        problems=found.problems,
        needs_attention=bool(found.problems),
    )
    db.add(record)
    for name, data, parsed in found.files:
        if not intake.already_have(db, data):
            intake.store(db, storage, mailbox.restaurant_id, data, parsed, name, record)
            record.invoice_count += 1
            db.flush()  # so that the same file twice in one message is noticed


# --- Going over the mailbox -------------------------------------------------------------


def _ok(reply: tuple) -> list:
    status, data = reply
    if status != "OK":
        raise MailboxError(UNREACHABLE)
    return data


def _new_uids(imap: imaplib.IMAP4, mailbox: Mailbox) -> list[int]:
    if mailbox.last_uid:
        criteria = f"UID {mailbox.last_uid + 1}:*"
    else:
        day = utcnow() - timedelta(days=FIRST_DAYS)
        criteria = f"SINCE {day.day}-{MONTHS[day.month - 1]}-{day.year}"
    data = _ok(imap.uid("SEARCH", criteria))
    # "n:*" always includes the newest message, even an old one.
    return sorted(uid for uid in map(int, (data[0] or b"").split()) if uid > mailbox.last_uid)


def _fetch(imap: imaplib.IMAP4, uid: int) -> tuple[bytes, bool] | None:
    """The message, or only its headers if it is too large. None if it is gone by now."""
    size = _ok(imap.uid("FETCH", str(uid), "(RFC822.SIZE)"))
    if not size or size[0] is None:
        return None
    digits = size[0].split(b"RFC822.SIZE")[1].strip(b" )").split()[0]
    too_large = int(digits) > MAX_MESSAGE_BYTES
    # PEEK: the message stays unread.
    data = _ok(imap.uid("FETCH", str(uid), f"(BODY.PEEK[{'HEADER' if too_large else ''}])"))
    raw = next((item[1] for item in data if isinstance(item, tuple)), None)
    return None if raw is None else (raw, too_large)


def _read_all(db: Session, storage: Storage, mailbox: Mailbox, imap: imaplib.IMAP4) -> None:
    _ok(imap.select("INBOX", readonly=True))
    validity = imap.response("UIDVALIDITY")[1]
    validity = int(validity[0]) if validity and validity[0] else None
    if validity != mailbox.uid_validity:
        mailbox.uid_validity, mailbox.last_uid = validity, 0
        db.commit()
    for uid in _new_uids(imap, mailbox):
        fetched = _fetch(imap, uid)
        if fetched:
            take_in(db, storage, mailbox, *fetched)
        mailbox.last_uid = uid
        db.commit()  # each message on its own: a failure later loses nothing


def check(
    db: Session,
    storage: Storage,
    settings: Settings,
    connect: Callable[[Settings], imaplib.IMAP4] = connect,
) -> str | None:
    """Takes in what is new. Returns an error code, which is also shown to the user, or None."""
    restaurants = list(db.scalars(select(Restaurant.id).limit(2)))
    if len(restaurants) != 1:  # one mailbox can't tell whose invoice it is
        log.error("The invoice mailbox needs exactly one restaurant")
        return "mailbox_restaurant"
    set_tenant(db, restaurants[0])
    mailbox = db.scalar(select(Mailbox))
    if mailbox is None:
        mailbox = Mailbox(restaurant_id=restaurants[0], address="", last_uid=0)
        db.add(mailbox)
    if mailbox.address != settings.invoice_email:
        mailbox.address, mailbox.uid_validity, mailbox.last_uid = settings.invoice_email, None, 0
        mailbox.checked_at = None
    db.commit()

    error, imap = None, None
    try:
        imap = connect(settings)
        try:
            # Google shows app passwords with spaces in them.
            imap.login(settings.invoice_email, settings.invoice_email_password.replace(" ", ""))
        except imaplib.IMAP4.abort:
            raise
        except (imaplib.IMAP4.error, UnicodeEncodeError):
            raise MailboxError(LOGIN) from None
        _read_all(db, storage, mailbox, imap)
    except MailboxError as e:
        error = e.code
    except (OSError, imaplib.IMAP4.error) as e:
        log.warning("mailbox: %s", type(e).__name__)
        error = UNREACHABLE
    finally:
        if imap is not None:
            with contextlib.suppress(OSError, imaplib.IMAP4.error):
                imap.logout()
    db.rollback()
    mailbox.error = error
    if error is None:
        mailbox.checked_at = utcnow()
    db.commit()
    return error
