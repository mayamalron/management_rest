"""Reads sales exports from any POS: finds the table in the file and applies a column mapping."""

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal

from app.core.timeutil import ISRAEL_TZ, utcnow
from app.schemas.sales import ColumnMapping
from app.services.invoice_math import parse_number, round_money

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 50_000
# Sales known only by date count as made at this hour: after a stock count that day, normally.
EVENING = time(22, 0)

HEADER_WORDS = {
    "item": ("שם פריט", "תיאור", "פריט", "מוצר", "מנה", "שם", "item", "product", "name", "descr"),
    "quantity": ("כמות", "יחידות", "qty", "quantity", "units", "count"),
    "date": ("תאריך", "יום", "date", "time"),
    "total": ('סה"כ', "סהכ", "סה״כ", "סכום", "הכנסה", "פדיון", "total", "amount", "revenue"),
    "unit_price": ("מחיר", "price"),
}


class SalesFileError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Table:
    header: list[str]
    rows: list[tuple[int, list[str]]]  # (line in the file, cells)


@dataclass(frozen=True)
class SaleRow:
    item: str
    quantity: Decimal
    unit_price: Decimal | None
    total: Decimal | None
    sold_at: datetime


def _decode(data: bytes) -> str:
    if data[:4] == b"PK\x03\x04" or data[:4] == b"\xd0\xcf\x11\xe0":
        raise SalesFileError("sales_file_excel")
    utf16 = data[:2] in (b"\xff\xfe", b"\xfe\xff")
    encodings = ["utf-16"] if utf16 else ["utf-8-sig", "cp1255"]  # cp1255: Hebrew Windows
    for encoding in encodings:
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" not in text:
            return text
    raise SalesFileError("sales_file_unreadable")


def read_table(data: bytes) -> Table:
    text = _decode(data)
    best: list[tuple[int, list[str]]] = []
    for delimiter in ",;\t|":
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
        try:
            rows = [(reader.line_num, [c.strip() for c in row]) for row in reader]
        except csv.Error:
            continue
        rows = [(n, row) for n, row in rows if any(row)]
        if _width(rows) > _width(best):
            best = rows
    width = _width(best)
    if width < 2:
        raise SalesFileError("sales_file_unreadable")
    # Exports often start with a title and dates: the header is the first row of full width.
    start = next(i for i, (_, row) in enumerate(best) if sum(map(bool, row)) >= width)
    header, rows = best[start][1], best[start + 1 :]
    if not rows:
        raise SalesFileError("sales_file_empty")
    if len(rows) > MAX_ROWS:
        raise SalesFileError("sales_file_too_long")
    return Table(header, rows)


def _width(rows: list[tuple[int, list[str]]]) -> int:
    """Number of filled cells in a typical row."""
    counts = [sum(map(bool, row)) for _, row in rows[:200]]
    return max(set(counts), key=lambda n: (counts.count(n), n), default=0)


def suggest_mapping(header: list[str]) -> dict[str, int | None]:
    return match_header(header, HEADER_WORDS)


def match_header(
    header: list[str], header_words: dict[str, tuple[str, ...]]
) -> dict[str, int | None]:
    """The column whose title has one of the words, for each field."""
    found: dict[str, int | None] = {}
    names = [h.casefold() for h in header]
    for field, words in header_words.items():
        found[field] = next(
            (
                i
                for word in words
                for i, name in enumerate(names)
                if word in name and i not in found.values()
            ),
            None,
        )
    return found


def parse_date(text: str) -> datetime | None:
    """Day first, as in Israel; or ISO. Without a time it is taken as the evening."""
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)", text)
    if m:
        year, month, day = map(int, m.groups())
    else:
        m = re.match(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})(?!\d)", text)
        if not m:
            return None
        day, month, year = map(int, m.groups())
        year += 2000 if year < 100 else 0
    clock = re.match(r"[T ,]+(\d{1,2}):(\d{2})", text[m.end() :])
    try:
        at = time(int(clock[1]), int(clock[2])) if clock else EVENING
        return datetime.combine(date(year, month, day), at, ISRAEL_TZ)
    except ValueError:
        return None


def evening_of(day: date) -> datetime:
    """When sales of a day are taken to have happened: that evening, or now if it is today."""
    return min(datetime.combine(day, EVENING, ISRAEL_TZ), utcnow())


def read_rows(
    table: Table, mapping: ColumnMapping, sold_on: date | None
) -> tuple[list[SaleRow], list[tuple[int, str]]]:
    """The sales, and (line, problem) for rows that can't be used."""
    rows, problems = [], []
    now = utcnow()
    for line, cells in table.rows:

        def cell(index: int | None, cells: list[str] = cells) -> str:
            return cells[index] if index is not None and index < len(cells) else ""

        item = cell(mapping.item)[:300]
        quantity = parse_number(cell(mapping.quantity))
        if not item or quantity == 0:
            continue  # a subtotal or an empty line
        if quantity is None or abs(quantity) > 100_000:
            problems.append((line, "bad_quantity"))
            continue
        if mapping.date is None:
            sold_at = evening_of(sold_on)
        else:
            sold_at = parse_date(cell(mapping.date))
            if sold_at is None or sold_at.date() > now.astimezone(ISRAEL_TZ).date():
                problems.append((line, "bad_date"))
                continue
            sold_at = min(sold_at, now)
        total = parse_number(cell(mapping.total))
        price = parse_number(cell(mapping.unit_price))
        if total is None and price is not None:
            total = price * quantity
        elif price is None and total is not None:
            price = total / quantity
        rows.append(
            SaleRow(
                item=item,
                quantity=quantity.quantize(Decimal("0.001")),
                unit_price=None if price is None else round_money(abs(price)),
                total=None if total is None else round_money(total),
                sold_at=sold_at,
            )
        )
    return rows, problems
