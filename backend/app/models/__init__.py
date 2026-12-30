"""Import every model here so Alembic and the tenant scoping see the full metadata."""

from app.models.base import Base, TenantMixin
from app.models.enums import (
    InvoiceStatus,
    MovementType,
    Role,
    SaleSource,
    ServingUnit,
    WineColor,
)
from app.models.inventory import CompetitorPrice, Sale, StockMovement
from app.models.invoice import Invoice, InvoiceLine
from app.models.restaurant import Restaurant, User
from app.models.wine import MenuListing, MenuPriceHistory, Supplier, Wine, WineCost

__all__ = [
    "Base",
    "CompetitorPrice",
    "Invoice",
    "InvoiceLine",
    "InvoiceStatus",
    "MenuListing",
    "MenuPriceHistory",
    "MovementType",
    "Restaurant",
    "Role",
    "Sale",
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
