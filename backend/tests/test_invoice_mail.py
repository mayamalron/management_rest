import imaplib
import io
import ssl
from datetime import timedelta
from email.message import EmailMessage
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.storage import LocalStorage
from app.core.timeutil import utcnow
from app.models import Invoice, InvoiceStatus, Mailbox, MailMessage
from app.services import invoice_mail
from tests.conftest import csrf_headers, login
from tests.imap_server import FakeMailbox

FIXTURES = Path(__file__).parents[1] / "fixtures"
PDF = (FIXTURES / "invoice_hebrew.pdf").read_bytes()
PHOTO = (FIXTURES / "invoice_photo.jpg").read_bytes()
ADDRESS = "invoices@example.com"


def picture(width: int, height: int) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(out, "PNG")
    return out.getvalue()


def mail(*files, subject="חשבונית מס 1234", inline=()) -> EmailMessage:
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = "יקב הדוגמה <office@winery.example>", ADDRESS, subject
    m.set_content("מצורפת חשבונית")
    for name, data in files:
        kind = ("application", "pdf") if name.endswith("pdf") else ("application", "octet-stream")
        m.add_attachment(data, *kind, filename=name)
    for name, data in inline:
        m.add_attachment(data, "image", "png", filename=name, disposition="inline", cid="<x>")
    return m


@pytest.fixture
def box():
    fake = FakeMailbox()
    yield fake
    fake.close()


@pytest.fixture
def settings(app):
    s = get_settings().model_copy(
        update={
            "invoice_email": ADDRESS,
            "invoice_email_password": "abcd abcd abcd abcd",  # as Google shows it
        }
    )
    app.dependency_overrides[get_settings] = lambda: s
    return s


@pytest.fixture
def tenant(make_tenant):
    return make_tenant("a")


@pytest.fixture
def check(tenant, new_session, tmp_path, settings, box):
    def run():
        with new_session() as s:
            return invoice_mail.check(
                s, LocalStorage(tmp_path), settings, lambda _: imaplib.IMAP4("127.0.0.1", box.port)
            )

    return run


@pytest.fixture
def show(client, tenant, check):
    login(client, tenant.sommelier.email)
    return lambda: client.get("/api/invoice-mailbox").json()


def codes(shown: dict) -> list[list[str]]:
    return [[p["code"] for p in m["problems"]] for m in shown["attention"]]


def test_invoice_comes_in_and_waits_for_a_person(client, box, check, show):
    box.add(mail(("חשבונית.pdf", PDF)))
    assert check() is None
    [invoice] = client.get("/api/invoices").json()
    assert (invoice["status"], invoice["filename"]) == ("uploaded", "חשבונית.pdf")
    assert invoice["email_from"] == "יקב הדוגמה <office@winery.example>"
    page = client.get(f"/api/invoices/{invoice['id']}/pages/1")
    assert page.status_code == 200 and page.content[:2] == b"\xff\xd8"
    shown = show()
    assert (shown["address"], shown["error"], shown["attention"]) == (ADDRESS, None, [])
    assert shown["checked_at"]


def test_mailbox_is_only_read(box, check):
    box.add(mail(("a.pdf", PDF)))
    check()
    assert {c.split()[0] for c in box.commands} == {
        "CAPABILITY", "LOGIN", "EXAMINE", "UID", "LOGOUT"
    }  # fmt: skip
    assert "BODY[" not in " ".join(box.commands)  # it would mark the message as read


def test_each_message_once(client, db, box, check, show):
    box.add(mail(("a.pdf", PDF)))
    for _ in range(2):
        assert check() is None
    [invoice] = client.get("/api/invoices").json()
    # Deleting it here doesn't bring it back, not even when the mailbox is renumbered.
    client.delete(f"/api/invoices/{invoice['id']}", headers=csrf_headers(client))
    box.validity = 2
    box.add(mail(subject="חדש"))
    assert check() is None
    assert client.get("/api/invoices").json() == []
    assert db.scalar(select(func.count()).select_from(MailMessage)) == 2


def test_same_file_again_is_not_a_second_invoice(client, box, check, show):
    box.add(mail(("a.pdf", PDF), ("copy.pdf", PDF)))
    box.add(mail(("reminder.pdf", PDF), subject="תזכורת"))
    check()
    assert len(client.get("/api/invoices").json()) == 1
    assert show()["attention"] == []


def test_photos_and_logos(client, box, check, show):
    big, logo = picture(1200, 1600), picture(300, 80)
    box.add(mail(("doc.pdf", PDF), inline=[("banner.png", big), ("logo.png", logo)]))
    check()
    assert [i["filename"] for i in client.get("/api/invoices").json()] == ["doc.pdf"]
    box.add(mail(inline=[("IMG_1.png", big), ("logo.png", logo)]))  # a photo sent from a phone
    box.add(mail(inline=[("logo.png", logo)], subject="רק לוגו"))
    check()
    assert {i["filename"] for i in client.get("/api/invoices").json()} == {"doc.pdf", "IMG_1.png"}
    assert codes(show()) == [["mail_no_file"]]


def test_forwarded_message(client, box, check, show):
    outer = EmailMessage()
    outer["From"], outer["Subject"] = "me@example.com", "Fwd"
    outer.set_content("ראו מצורף")
    outer.add_attachment(mail(("inside.pdf", PDF)))
    box.add(outer)
    check()
    assert [i["filename"] for i in client.get("/api/invoices").json()] == ["inside.pdf"]


def test_messages_that_need_a_person(client, box, check, show, monkeypatch):
    box.add(mail(subject="החשבונית בקישור"))
    box.add(mail(("table.xlsx", b"PK\x03\x04"), subject="אקסל"))
    box.add(mail(("broken.pdf", b"%PDF-1.4 broken"), ("ok.jpg", PHOTO), subject="חצי"))
    check()
    monkeypatch.setattr(invoice_mail, "MAX_MESSAGE_BYTES", 10)
    box.add(mail(("huge.pdf", PDF), subject="ענק"))
    check()
    shown = show()
    assert {m["subject"]: [p["code"] for p in m["problems"]] for m in shown["attention"]} == {
        "החשבונית בקישור": ["mail_no_file"],
        "אקסל": ["file_type_unsupported"],
        "חצי": ["file_damaged"],
        "ענק": ["mail_too_large"],
    }
    assert [i["filename"] for i in client.get("/api/invoices").json()] == ["ok.jpg"]

    first = shown["attention"][0]["id"]
    url = f"/api/invoice-mailbox/messages/{first}/handled"
    assert client.post(url, headers=csrf_headers(client)).status_code == 204
    assert first not in [m["id"] for m in show()["attention"]]


def test_odd_messages_dont_stop_the_mailbox(client, box, check, show):
    box.messages[1] = b"\xff\xfe not an email \x00"
    box.messages[2] = b"From: =?x?b?!!?= <\nDate: nonsense\nSubject: \x00\n\nhi"
    box.messages[3] = mail(("a.pdf", PDF)).as_bytes()
    assert check() is None
    assert len(client.get("/api/invoices").json()) == 1
    assert len(show()["attention"]) == 2


def test_wrong_password_and_no_connection(box, check, show, db):
    box.password = "other"
    assert check() == "mailbox_login"
    assert (show()["error"], show()["checked_at"]) == ("mailbox_login", None)

    box.password = "abcdabcdabcdabcd"
    box.add(mail(("a.pdf", PDF)))
    box.break_on_uid = box.add(mail(("b.jpg", PHOTO)))
    assert check() == "mailbox_unreachable"
    assert db.scalar(select(func.count()).select_from(Invoice)) == 1  # the first one is kept
    box.break_on_uid = None
    assert check() is None
    assert db.scalar(select(func.count()).select_from(Invoice)) == 2
    assert show()["error"] is None

    db.scalar(select(Mailbox)).checked_at = utcnow() - timedelta(hours=1)
    db.commit()
    assert show()["error"] == "mailbox_stopped"


def test_server_certificate_is_checked(box, settings, monkeypatch):
    used = {}
    monkeypatch.setattr(imaplib, "IMAP4_SSL", lambda host, **kw: used.update(kw, host=host))
    invoice_mail.connect(settings)
    assert used["host"] == "imap.gmail.com" and used["timeout"]
    context = used["ssl_context"]
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED


def test_needs_exactly_one_restaurant(make_tenant, box, check):
    make_tenant("b")
    box.add(mail(("a.pdf", PDF)))
    assert check() == "mailbox_restaurant"
    assert box.commands == []


def test_who_can_see_the_mailbox(client, make_tenant, tenant, db, box, check, app):
    box.add(mail())
    check()
    login(client, tenant.staff.email)
    assert client.get("/api/invoice-mailbox").status_code == 403
    other = make_tenant("b")
    login(client, other.owner.email)
    assert client.get("/api/invoice-mailbox").json()["attention"] == []
    message = db.scalar(select(MailMessage.id))
    url = f"/api/invoice-mailbox/messages/{message}/handled"
    assert client.post(url, headers=csrf_headers(client)).status_code == 404

    del app.dependency_overrides[get_settings]  # nothing set up
    if not get_settings().invoice_mailbox_set:
        assert client.get("/api/invoice-mailbox").json()["address"] is None
    assert db.scalar(select(func.count()).where(Invoice.status == InvoiceStatus.confirmed)) == 0
