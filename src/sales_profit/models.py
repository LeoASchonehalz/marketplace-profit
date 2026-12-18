"""Common data model shared by every marketplace adapter.

The adapters convert each marketplace format into these classes, so the
rest of the system never needs to know where the data came from.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum


class OrderStatus(Enum):
    IN_PROGRESS = "em andamento"
    COMPLETED = "concluído"
    CANCELLED = "cancelado"
    RETURNED = "devolvido"


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    cost: Decimal | None  # None means "custo pendente", never zero


@dataclass(frozen=True)
class Listing:
    marketplace: str
    external_id: str
    title: str
    seller_sku: str | None = None  # SKU typed by the seller on the marketplace
    product_sku: str | None = None  # filled when linked to a Product


@dataclass(frozen=True)
class OrderItem:
    """One product line of an order. Money values are totals for the line."""

    listing_external_id: str
    quantity: int
    revenue: Decimal  # gross revenue of the line (price x quantity)
    fees: Decimal  # commission and marketplace fees, as a positive cost
    seller_shipping: Decimal  # shipping paid by the seller, as a positive cost
    adjustments: Decimal = Decimal("0")  # unexplained differences, signed (+ credit, - debit)
    status: "OrderStatus | None" = None  # item-level status when it differs from the order
    unit_cost_at_sale: Decimal | None = None  # filled from the product catalog


@dataclass(frozen=True)
class Order:
    marketplace: str
    external_id: str
    order_date: date
    status: OrderStatus
    items: tuple[OrderItem, ...] = field(default_factory=tuple)

    @property
    def key(self) -> tuple[str, str]:
        """Unique identity of an order across all imports."""
        return (self.marketplace, self.external_id)
