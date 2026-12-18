from datetime import date
from decimal import Decimal

import pytest

from sales_profit.adapters import get_adapter
from sales_profit.catalog import link_listings, load_links, load_products
from sales_profit.importer import OrderBook
from sales_profit.report import build_report

D = Decimal
TAX = D("0.06")


@pytest.fixture
def data(sample_dir):
    products = load_products(sample_dir / "products.csv")
    book = OrderBook()
    book.add(get_adapter("shopee").load(sample_dir / "shopee_pedidos.csv"))
    book.add(get_adapter("mercadolivre").load(sample_dir / "mercadolivre_vendas.csv"))
    linked = link_listings(list(book.listings.values()), products, load_links(sample_dir / "links.csv"))
    listings = {(l.marketplace, l.external_id): l for l in linked}
    return list(book.orders.values()), listings, products


def by_id(summaries):
    return {key.id: summary for key, summary in summaries.items()}


def test_product_profit_across_marketplaces(data):
    report = build_report(*data, TAX)
    mug = by_id(report.by_product)["CAN-001"]
    # Shopee: sales 149.70 - fees 29.94 - tax 8.982 - cost 55.50 = 55.278
    #         return loss -(9.98 + 12.00) = -21.98
    # ML:     156.00 - 21.06 - 18.90 - 9.36 - 55.50 = 51.18
    assert mug.units_sold == 6
    assert mug.revenue == D("305.70")
    assert mug.known_profit == D("84.478")
    assert mug.returned_units == 1
    assert mug.returns_loss == D("-21.98")


def test_product_by_marketplace(data):
    report = build_report(*data, TAX)
    pairs = {(k.id, m): s for (k, m), s in report.by_product_and_marketplace.items()}
    assert pairs[("CAN-001", "mercadolivre")].profit == D("51.18")
    assert pairs[("CAN-001", "shopee")].profit == D("33.298")


def test_cancelled_order_not_in_revenue(data):
    report = build_report(*data, TAX)
    bottle = by_id(report.by_product)["GAR-002"]
    assert bottle.revenue == D("164.80")  # SP1003 cancelled is not counted
    assert len(bottle.cancelled_orders) == 1


def test_pending_cost_is_not_computed(data):
    report = build_report(*data, TAX)
    lamp = by_id(report.by_product)["LUM-004"]
    assert lamp.cost_pending
    assert lamp.profit is None
    assert lamp.margin is None
    assert lamp.revenue == D("129.00")


def test_marketplace_with_some_pending_cost_is_partial(data):
    report = build_report(*data, TAX)
    shopee = report.by_marketplace["shopee"]
    assert shopee.is_partial
    assert shopee.margin is None


def test_manual_and_missing_links(data):
    report = build_report(*data, TAX)
    products = by_id(report.by_product)
    assert products["POR-003"].units_sold == 2  # linked by links.csv
    unlinked = products["mercadolivre:MLB900005"]
    assert unlinked.profit is None
    assert [l.external_id for l in report.unlinked_listings] == ["MLB900005"]


def test_period_filter(data):
    report = build_report(*data, TAX, start=date(2026, 12, 6), end=date(2026, 12, 7))
    assert report.total.revenue == D("84.90") + D("49.80")


def test_totals_match_sum_of_marketplaces(data):
    report = build_report(*data, TAX)
    assert report.total.revenue == sum(s.revenue for s in report.by_marketplace.values())
    assert report.total.known_profit == sum(s.known_profit for s in report.by_marketplace.values())
