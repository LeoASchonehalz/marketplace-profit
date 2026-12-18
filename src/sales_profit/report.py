"""Aggregates order lines into profit per product and per marketplace.

Each order item must already carry its unit cost (unit_cost_at_sale);
None means "custo pendente". Sums are done in plain Python with Decimal. pandas would turn the values
into float, which is exactly what we must avoid with money.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .catalog import ListingKey
from .models import Listing, Order, OrderItem, Product
from .money import ZERO
from .profit import LineKind, compute_line


@dataclass
class Summary:
    units_sold: int = 0
    # Sales columns: returns and cancellations excluded.
    revenue: Decimal = ZERO
    fees: Decimal = ZERO
    shipping: Decimal = ZERO
    tax: Decimal = ZERO
    adjustments: Decimal = ZERO
    product_cost: Decimal = ZERO
    known_profit: Decimal = ZERO  # profit of lines whose cost is known
    pending_units: int = 0  # units sold without a registered cost
    returned_units: int = 0
    returns_loss: Decimal = ZERO  # negative; already included in known_profit
    cancelled_orders: set[tuple[str, str]] = field(default_factory=set)

    @property
    def cost_pending(self) -> bool:
        return self.pending_units > 0

    @property
    def profit(self) -> Decimal | None:
        """None when every sale lacks cost: nothing honest to show."""
        if self.cost_pending and self.pending_units == self.units_sold:
            return None
        return self.known_profit

    @property
    def is_partial(self) -> bool:
        """Some sales have cost, some don't: the profit is incomplete."""
        return self.cost_pending and self.profit is not None

    @property
    def margin(self) -> Decimal | None:
        if self.cost_pending or self.revenue == 0:
            return None
        return self.known_profit / self.revenue


@dataclass(frozen=True)
class ProductKey:
    """A product, or an unlinked listing shown on its own."""

    id: str
    label: str
    linked: bool


@dataclass
class Report:
    by_product: dict[ProductKey, Summary]
    by_marketplace: dict[str, Summary]
    by_product_and_marketplace: dict[tuple[ProductKey, str], Summary]
    by_month: dict[str, Summary]  # "2026-11" -> summary, in date order
    total: Summary
    unlinked_listings: list[Listing]


def _product_key(listing: Listing, products: dict[str, Product]) -> ProductKey:
    if listing.product_sku is not None:
        product = products[listing.product_sku]
        return ProductKey(product.sku, f"{product.name} ({product.sku})", True)
    return ProductKey(
        f"{listing.marketplace}:{listing.external_id}",
        f"Sem vínculo: {listing.title} ({listing.external_id})",
        False,
    )


def _add(summary: Summary, order: Order, item: OrderItem, tax_rate: Decimal) -> None:
    line = compute_line(item, order.status, tax_rate)
    if line.kind is LineKind.CANCELLED:
        summary.cancelled_orders.add(order.key)
        return
    if line.kind is LineKind.RETURN:
        # Returns stay out of the sales columns and show up only as a loss.
        summary.returned_units += line.quantity
        summary.returns_loss += line.profit
        summary.known_profit += line.profit
        return
    summary.units_sold += line.quantity
    summary.revenue += line.revenue
    summary.fees += line.fees
    summary.shipping += line.shipping
    summary.adjustments += line.adjustments
    summary.tax += line.tax
    if line.cost_pending:
        summary.pending_units += line.quantity
    else:
        summary.product_cost += line.product_cost
        summary.known_profit += line.profit


def build_report(
    orders: list[Order],
    listings: dict[ListingKey, Listing],
    products: dict[str, Product],
    tax_rate: Decimal,
    start: date | None = None,
    end: date | None = None,
    marketplace: str | None = None,
    product_id: str | None = None,
) -> Report:
    """Filters: period (start/end, inclusive), marketplace and product.

    product_id is a ProductKey.id: the SKU, or "marketplace:listing" for an
    unlinked listing.
    """
    by_product: dict[ProductKey, Summary] = {}
    by_marketplace: dict[str, Summary] = {}
    by_pair: dict[tuple[ProductKey, str], Summary] = {}
    by_month: dict[str, Summary] = {}
    total = Summary()

    for order in sorted(orders, key=lambda o: o.order_date):
        if start and order.order_date < start or end and order.order_date > end:
            continue
        if marketplace and order.marketplace != marketplace:
            continue
        month = order.order_date.strftime("%Y-%m")
        for item in order.items:
            listing = listings[(order.marketplace, item.listing_external_id)]
            key = _product_key(listing, products)
            if product_id and key.id != product_id:
                continue
            for summary in (
                by_product.setdefault(key, Summary()),
                by_marketplace.setdefault(order.marketplace, Summary()),
                by_pair.setdefault((key, order.marketplace), Summary()),
                by_month.setdefault(month, Summary()),
                total,
            ):
                _add(summary, order, item, tax_rate)

    unlinked = sorted(
        (l for l in listings.values() if l.product_sku is None),
        key=lambda l: (l.marketplace, l.external_id),
    )
    return Report(by_product, by_marketplace, by_pair, by_month, total, unlinked)
