from datetime import date
from decimal import Decimal

import pytest

from conftest import LINKS_FILE, ML_FILE, PRODUCTS_FILE, SHOPEE_FILE
from sales_profit.adapters import get_adapter
from sales_profit.catalog import apply_current_costs, link_listings, load_links, load_products
from sales_profit.importer import OrderBook
from sales_profit.money import round_cents
from sales_profit.report import build_report

D = Decimal
TAX = D("0.06")

# Expected result from docs/formatos-marketplaces.md, section 5
# (6% tax, sales only: no cancellations and no returns).
# product, marketplace, units, revenue, fees, shipping, tax, cost, profit
EXPECTED = [
    ("CAN-350", "mercadolivre", 5, "199.50", "51.47", "5.62", "11.97", "70.00", "60.44"),
    ("FONE-X-PT", "mercadolivre", 2, "259.80", "36.15", "39.73", "15.59", "124.00", "44.33"),
    ("LUM-USB", "mercadolivre", 2, "119.80", "27.38", "0.00", "7.19", None, None),
    ("CAN-350", "shopee", 3, "128.70", "38.52", "0.00", "7.72", "42.00", "40.46"),
    ("FONE-X-PT", "shopee", 2, "279.80", "79.90", "0.00", "16.79", "124.00", "59.11"),
    ("LUM-USB", "shopee", 1, "64.90", "17.48", "0.00", "3.89", None, None),
]


@pytest.fixture(scope="module")
def data():
    products = load_products(PRODUCTS_FILE)
    book = OrderBook()
    book.add(get_adapter("mercadolivre").load(ML_FILE))
    book.add(get_adapter("shopee").load(SHOPEE_FILE))
    linked = link_listings(list(book.listings.values()), products, load_links(LINKS_FILE))
    listings = {(l.marketplace, l.external_id): l for l in linked}
    orders = apply_current_costs(list(book.orders.values()), listings, products)
    return orders, listings, products


@pytest.fixture(scope="module")
def report(data):
    return build_report(*data, TAX)


def pairs(report):
    return {(k.id, m): s for (k, m), s in report.by_product_and_marketplace.items()}


@pytest.mark.parametrize("row", EXPECTED, ids=lambda r: f"{r[0]}-{r[1]}")
def test_matches_expected_table(report, row):
    sku, marketplace, units, revenue, fees, shipping, tax, cost, profit = row
    s = pairs(report)[(sku, marketplace)]
    assert s.units_sold == units
    assert s.revenue == D(revenue)
    assert s.fees == D(fees)
    assert s.shipping == D(shipping)
    assert round_cents(s.tax) == D(tax)
    if cost is None:
        assert s.cost_pending and s.profit is None
    else:
        sales_profit = s.known_profit - s.returns_loss
        assert s.product_cost == D(cost)
        assert round_cents(sales_profit) == D(profit)


def test_return_is_a_separate_loss(report):
    headphone = pairs(report)[("FONE-X-PT", "shopee")]
    assert headphone.returned_units == 1
    assert headphone.returns_loss == D("-20.00")  # service fee; commission was refunded
    assert round_cents(headphone.profit) == D("59.11") - D("20.00")


def test_cancelled_orders_are_counted_but_not_billed(report):
    assert len(pairs(report)[("FONE-X-PT", "mercadolivre")].cancelled_orders) == 1
    assert len(pairs(report)[("CAN-350", "shopee")].cancelled_orders) == 1


def test_manual_link_joins_different_skus(report):
    assert ("FONE-X-PT", "shopee") in pairs(report)
    assert report.unlinked_listings == []


def test_marketplace_with_pending_cost_is_partial(report):
    assert report.by_marketplace["shopee"].is_partial
    assert report.by_marketplace["shopee"].margin is None


def test_product_margin(report):
    mug = next(s for k, s in report.by_product.items() if k.id == "CAN-350")
    assert round_cents(mug.margin * 100) == D("30.74")  # (60.44 + 40.46) / 328.20


def test_period_filter(data):
    report = build_report(*data, TAX, start=date(2026, 11, 1), end=date(2026, 11, 3))
    # ML 2000001001 (39.90) and Shopee 2611FICT01 (85.80)
    assert report.total.revenue == D("125.70")


def test_unlinked_listing_without_manual_link(data):
    orders, listings, products = data
    from dataclasses import replace
    listings = {k: replace(l, product_sku=None) if k == ("shopee", "FONEX-PRETO") else l for k, l in listings.items()}
    orders = apply_current_costs(orders, listings, products)
    report = build_report(orders, listings, products, TAX)
    assert [l.external_id for l in report.unlinked_listings] == ["FONEX-PRETO"]
    assert any(not k.linked for k in report.by_product)


def test_totals_match_sum_of_marketplaces(report):
    assert report.total.revenue == sum(s.revenue for s in report.by_marketplace.values())
    assert report.total.known_profit == sum(s.known_profit for s in report.by_marketplace.values())


def test_filter_by_marketplace(data):
    report = build_report(*data, TAX, marketplace="shopee")
    assert list(report.by_marketplace) == ["shopee"]
    assert report.total.revenue == D("473.40")


def test_filter_by_product(data):
    report = build_report(*data, TAX, product_id="CAN-350")
    assert [k.id for k in report.by_product] == ["CAN-350"]
    assert report.total.revenue == D("328.20")


def test_by_month(data):
    report = build_report(*data, TAX)
    assert list(report.by_month) == ["2026-11"]
    assert report.by_month["2026-11"].revenue == report.total.revenue
