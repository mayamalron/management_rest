"""Import every model here so Alembic and the tenant scoping see the full metadata."""

from app.models.base import Base, TenantMixin
from app.models.enums import (
    DocumentType,
    InvoiceStatus,
    LineAction,
    MovementType,
    PageFormat,
    PriceRounding,
    Role,
    SaleSource,
    ServingUnit,
    WineColor,
)
from app.models.inventory import CompetitorPrice, PosItem, Sale, SaleBatch, StockMovement
from app.models.invoice import Invoice, InvoiceLine
from app.models.mail import Mailbox, MailMessage
from app.models.menu import GeneratedMenu, MenuSettings
from app.models.pricing import PriceSuggestion, PricingSettings
from app.models.restaurant import Restaurant, User
from app.models.wine import MenuListing, MenuPriceHistory, Supplier, Wine, WineCost

__all__ = [
    "Base",
    "CompetitorPrice",
    "DocumentType",
    "GeneratedMenu",
    "Invoice",
    "InvoiceLine",
    "InvoiceStatus",
    "LineAction",
    "MailMessage",
    "Mailbox",
    "MenuListing",
    "MenuPriceHistory",
    "MenuSettings",
    "MovementType",
    "PageFormat",
    "PosItem",
    "PriceRounding",
    "PriceSuggestion",
    "PricingSettings",
    "Restaurant",
    "Role",
    "Sale",
    "SaleBatch",
    "SaleSource",
    "ServingUnit",
    "StockMovement",
    "Supplier",
    "TenantMixin",
    "User",
    "Wine",
    "WineColor",
    "WineCost",
]
