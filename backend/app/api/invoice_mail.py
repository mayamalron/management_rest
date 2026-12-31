"""The invoice mailbox, as shown on the invoices screen."""

import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import menu_editor
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.timeutil import utcnow
from app.models import Mailbox, MailMessage, User

router = APIRouter(prefix="/invoice-mailbox", tags=["invoices"])

STOPPED_AFTER = timedelta(minutes=30)


class MailProblem(BaseModel):
    filename: str | None
    code: str


class MailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sender: str
    subject: str
    sent_at: datetime
    invoice_count: int
    problems: list[MailProblem]


class MailboxOut(BaseModel):
    address: str | None  # None: no mailbox is set up
    checked_at: datetime | None
    error: str | None
    attention: list[MailOut]


@router.get("", response_model=MailboxOut)
def mailbox(
    db: Session = Depends(get_db),
    _user: User = Depends(menu_editor),
    settings: Settings = Depends(get_settings),
) -> MailboxOut:
    waiting = select(MailMessage).where(MailMessage.needs_attention)
    attention = list(db.scalars(waiting.order_by(MailMessage.sent_at.desc()).limit(50)))
    if not settings.invoice_mailbox_set:
        return MailboxOut(address=None, checked_at=None, error=None, attention=attention)
    box = db.scalar(select(Mailbox).where(Mailbox.address == settings.invoice_email))
    checked_at, error = (box.checked_at, box.error) if box else (None, None)
    if error is None and checked_at and utcnow() - checked_at > STOPPED_AFTER:
        error = "mailbox_stopped"
    return MailboxOut(
        address=settings.invoice_email, checked_at=checked_at, error=error, attention=attention
    )


@router.post("/messages/{message_id}/handled", status_code=status.HTTP_204_NO_CONTENT)
def handled(
    message_id: uuid.UUID, db: Session = Depends(get_db), _user: User = Depends(menu_editor)
) -> None:
    message = db.get(MailMessage, message_id)
    if message is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="mail_not_found")
    message.needs_attention = False
    db.commit()
