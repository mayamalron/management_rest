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


class MovementType(StrEnum):
    received = "received"
    sold = "sold"
    adjustment = "adjustment"
    breakage = "breakage"


class ServingUnit(StrEnum):
    bottle = "bottle"
    glass = "glass"


class SaleSource(StrEnum):
    manual = "manual"
    pos_import = "pos_import"
