"""Time helpers. Store timestamps in UTC (timestamptz); present them in Israel time."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

ISRAEL_TZ = ZoneInfo("Asia/Jerusalem")


def utcnow() -> datetime:
    return datetime.now(UTC)


def today_local() -> date:
    """Business 'today' for the restaurant (Asia/Jerusalem)."""
    return datetime.now(ISRAEL_TZ).date()


def format_date_he(d: date | datetime) -> str:
    """DD/MM/YYYY, converting aware datetimes to Israel time first."""
    if isinstance(d, datetime):
        d = d.astimezone(ISRAEL_TZ).date() if d.tzinfo else d.date()
    return d.strftime("%d/%m/%Y")
