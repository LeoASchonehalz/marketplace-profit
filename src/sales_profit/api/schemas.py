"""Response and request bodies.

Money is Decimal, and FastAPI/pydantic sends Decimal as a JSON string
("60.44"), not a number. JavaScript numbers are floats, so the frontend
receives exact values and decides how to show them.
"""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel

from ..money import CENT, round_cents
from ..report import ProductKey, Summary


class SummaryOut(BaseModel):
    units_sold: int
    revenue: Decimal
    fees: Decimal
    shipping: Decimal
    tax: Decimal
    adjustments: Decimal
    product_cost: Decimal | None  # null when some cost is pending
    profit: Decimal | None  # null when no sale has cost ("custo pendente")
    profit_is_partial: bool  # true when only part of the sales has cost
    margin_percent: Decimal | None
    pending_units: int
    returned_units: int
    returns_loss: Decimal  # positive amount lost with returns
    cancelled_orders: int

    @classmethod
    def from_summary(cls, s: Summary) -> "SummaryOut":
        return cls(
            units_sold=s.units_sold,
            revenue=round_cents(s.revenue),
            fees=round_cents(s.fees),
            shipping=round_cents(s.shipping),
            tax=round_cents(s.tax),
            adjustments=round_cents(s.adjustments),
            product_cost=None if s.cost_pending else round_cents(s.product_cost),
            profit=None if s.profit is None else round_cents(s.profit),
            profit_is_partial=s.is_partial,
            margin_percent=None if s.margin is None else (s.margin * 100).quantize(CENT),
            pending_units=s.pending_units,
            returned_units=s.returned_units,
            returns_loss=round_cents(-s.returns_loss),
            cancelled_orders=len(s.cancelled_orders),
        )


class ProductRef(BaseModel):
    id: str  # SKU, or "marketplace:listing" for an unlinked listing
    label: str
    linked: bool

    @classmethod
    def from_key(cls, key: ProductKey) -> "ProductRef":
        return cls(id=key.id, label=key.label, linked=key.linked)


class ProductSummary(BaseModel):
    product: ProductRef
    summary: SummaryOut


class MarketplaceSummary(BaseModel):
    marketplace: str
    label: str
    summary: SummaryOut


class ProductMarketplaceSummary(BaseModel):
    product: ProductRef
    marketplace: str
    label: str
    summary: SummaryOut


class MonthSummary(BaseModel):
    month: str  # "2026-11"
    summary: SummaryOut


class ListingOut(BaseModel):
    marketplace: str
    external_id: str
    title: str
    seller_sku: str | None
    product_sku: str | None
    link_source: str | None  # "auto", "manual" or null


class ReportFilters(BaseModel):
    start: date | None
    end: date | None
    marketplace: str | None
    product: str | None
    tax_rate_percent: Decimal


class ReportOut(BaseModel):
    filters: ReportFilters
    total: SummaryOut
    by_product: list[ProductSummary]
    by_marketplace: list[MarketplaceSummary]
    by_product_marketplace: list[ProductMarketplaceSummary]
    by_month: list[MonthSummary]
    unlinked_listings: list[ListingOut]


class MarketplaceOut(BaseModel):
    id: str
    label: str


class CostOut(BaseModel):
    valid_from: date
    unit_cost: Decimal


class ProductOut(BaseModel):
    sku: str
    name: str
    current_cost: Decimal | None
    cost_pending: bool
    cost_history: list[CostOut]


class LinkIn(BaseModel):
    sku: str


class OrderImportOut(BaseModel):
    file_name: str
    new_orders: int
    updated_orders: int
    unchanged_orders: int


class ProductImportOut(BaseModel):
    new_products: int
    cost_changes: int
    pending_costs: int
    linked_listings: int
    filled_items: int


class ImportHistoryOut(BaseModel):
    id: int
    marketplace: str
    file_name: str
    imported_at: datetime
    new_orders: int
    updated_orders: int
    unchanged_orders: int
