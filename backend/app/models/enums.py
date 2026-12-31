from enum import StrEnum


class Role(StrEnum):
    owner = "owner"
    sommelier = "sommelier"
    staff = "staff"


class WineColor(StrEnum):
    red = "red"
    white = "white"
    rose = "rose"
    orange = "orange"
    sparkling = "sparkling"
    dessert = "dessert"
    fortified = "fortified"


class PageFormat(StrEnum):
    booklet_a5 = "booklet_a5"  # A5 pages in fold order, as sent to print until now
    booklet_a4 = "booklet_a4"  # the same booklet, two pages per landscape A4 side
    a4 = "a4"
    custom = "custom"


class InvoiceStatus(StrEnum):
    uploaded = "uploaded"
    extracted = "extracted"
    reviewed = "reviewed"
    confirmed = "confirmed"
    failed = "failed"


class DocumentType(StrEnum):
    invoice = "invoice"
    delivery_note = "delivery_note"
    credit_note = "credit_note"
    other = "other"


class LineAction(StrEnum):
    """What confirming the invoice does with a line."""

    match = "match"  # receive stock of an existing wine
    create = "create"  # create the wine first
    skip = "skip"  # not a wine (delivery, deposit...), or left out by the user


class MovementType(StrEnum):
    received = "received"
    sold = "sold"
    adjustment = "adjustment"
    breakage = "breakage"


class ServingUnit(StrEnum):
    bottle = "bottle"
    glass = "glass"


class PriceRounding(StrEnum):
    nearest_1 = "nearest_1"
    nearest_5 = "nearest_5"
    nearest_10 = "nearest_10"
    ending_9 = "ending_9"


class SaleSource(StrEnum):
    manual = "manual"
    pos_import = "pos_import"
