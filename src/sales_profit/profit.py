"""Profit rule for a single order line.

profit = revenue - fees - seller shipping - tax - product cost + adjustments

Special cases:
- cancelled: ignored, it is not revenue and not loss;
- returned: no revenue, no tax, the product goes back to stock (no cost),
  but fees, shipping and adjustments the seller paid are a loss;
- no cost registered: profit is None ("custo pendente"), never cost = 0.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum

from .models import OrderItem, OrderStatus
from .money import ZERO


class LineKind(Enum):
    SALE = "venda"
    RETURN = "devolução"
    CANCELLED = "cancelado"


@dataclass(frozen=True)
class LineResult:
    kind: LineKind
    quantity: int
    revenue: Decimal
    fees: Decimal
    shipping: Decimal
    tax: Decimal
    adjustments: Decimal
    product_cost: Decimal | None
    profit: Decimal | None  # None when the cost is pending

    @property
    def cost_pending(self) -> bool:
        return self.profit is None


def compute_line(item: OrderItem, status: OrderStatus, tax_rate: Decimal) -> LineResult:
    """status is the order status; an item-level status, when present, wins."""
    if not ZERO <= tax_rate < 1:
        raise ValueError("tax_rate must be between 0 and 1, e.g. 0.06 for 6%")
    status = item.status or status

    if status is OrderStatus.CANCELLED:
        return LineResult(LineKind.CANCELLED, item.quantity, ZERO, ZERO, ZERO, ZERO, ZERO, ZERO, ZERO)

    if status is OrderStatus.RETURNED:
        loss = item.adjustments - item.fees - item.seller_shipping
        return LineResult(
            LineKind.RETURN, item.quantity, ZERO, item.fees,
            item.seller_shipping, ZERO, item.adjustments, ZERO, loss,
        )

    tax = item.revenue * tax_rate
    if item.unit_cost_at_sale is None:
        product_cost = None
        profit = None
    else:
        product_cost = item.unit_cost_at_sale * item.quantity
        profit = item.revenue - item.fees - item.seller_shipping - tax - product_cost + item.adjustments

    return LineResult(
        LineKind.SALE, item.quantity, item.revenue, item.fees,
        item.seller_shipping, tax, item.adjustments, product_cost, profit,
    )
