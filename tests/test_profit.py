from decimal import Decimal

import pytest

from sales_profit.models import OrderItem, OrderStatus
from sales_profit.profit import LineKind, compute_line

D = Decimal
TAX = D("0.06")


def item(cost="20.00", quantity=2, adjustments="0", status=None):
    return OrderItem(
        listing_external_id="L1",
        quantity=quantity,
        revenue=D("100.00"),
        fees=D("12.00"),
        seller_shipping=D("8.00"),
        adjustments=D(adjustments),
        status=status,
        unit_cost_at_sale=None if cost is None else D(cost),
    )


def test_sale_profit():
    result = compute_line(item(), OrderStatus.COMPLETED, TAX)
    # revenue 100 - fees 12 - shipping 8 - tax 6 - cost 40 = 34
    assert result.kind is LineKind.SALE
    assert result.revenue == D("100.00")
    assert result.tax == D("6.0000")
    assert result.profit == D("34.00")


def test_in_progress_counts_as_sale():
    assert compute_line(item(), OrderStatus.IN_PROGRESS, TAX).kind is LineKind.SALE


def test_cost_pending_never_treated_as_zero():
    result = compute_line(item(cost=None), OrderStatus.COMPLETED, TAX)
    assert result.cost_pending
    assert result.profit is None
    assert result.product_cost is None
    assert result.revenue == D("100.00")


def test_zero_cost_is_a_real_cost():
    result = compute_line(item(cost="0"), OrderStatus.COMPLETED, TAX)
    assert not result.cost_pending
    assert result.profit == D("74.00")


def test_cancelled_has_no_effect():
    result = compute_line(item(), OrderStatus.CANCELLED, TAX)
    assert result.kind is LineKind.CANCELLED
    assert result.revenue == 0
    assert result.profit == 0


def test_return_counts_fees_and_shipping_as_loss():
    result = compute_line(item(cost=None), OrderStatus.RETURNED, TAX)
    assert result.kind is LineKind.RETURN
    assert result.revenue == 0
    assert result.tax == 0
    assert result.profit == D("-20.00")


@pytest.mark.parametrize("rate", ["-0.01", "1"])
def test_invalid_tax_rate(rate):
    with pytest.raises(ValueError):
        compute_line(item(), OrderStatus.COMPLETED, D(rate))


def test_adjustments_enter_profit():
    result = compute_line(item(adjustments="-5.00"), OrderStatus.COMPLETED, TAX)
    assert result.profit == D("29.00")


def test_item_status_overrides_order_status():
    result = compute_line(item(status=OrderStatus.RETURNED), OrderStatus.COMPLETED, TAX)
    assert result.kind is LineKind.RETURN
