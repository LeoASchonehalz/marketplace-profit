from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from conftest import LINKS_FILE, PRODUCTS_FILE
from sales_profit.catalog import CatalogError
from sales_profit.db.catalog import (
    FIRST_COST_DATE, cost_on, import_links, import_products, link_listing,
)
from sales_profit.db.tables import ListingRow, ProductRow

pytestmark = pytest.mark.db
D = Decimal


def write_products(tmp_path, rows):
    path = tmp_path / "products.csv"
    path.write_text("sku,nome,custo\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return path


def product(session, sku):
    return session.scalar(select(ProductRow).where(ProductRow.sku == sku))


def test_first_cost_applies_to_the_past(session):
    stats = import_products(session, PRODUCTS_FILE)
    assert (stats.new_products, stats.cost_changes, stats.pending_costs) == (3, 2, 1)
    mug = product(session, "CAN-350")
    assert [(c.valid_from, c.unit_cost) for c in mug.costs] == [(FIRST_COST_DATE, D("14.00"))]
    assert product(session, "LUM-USB").costs == []


def test_cost_change_keeps_history(session, tmp_path):
    import_products(session, write_products(tmp_path, ["A,Produto A,10.00"]))
    import_products(session, write_products(tmp_path, ["A,Produto A,12.00"]), changes_from=date(2026, 12, 1))
    a = product(session, "A")
    assert cost_on(a, date(2026, 11, 30)) == D("10.00")
    assert cost_on(a, date(2026, 12, 1)) == D("12.00")


def test_reimport_same_costs_changes_nothing(session):
    import_products(session, PRODUCTS_FILE)
    stats = import_products(session, PRODUCTS_FILE)
    assert (stats.new_products, stats.cost_changes) == (0, 0)


def test_cost_on_without_cost_is_pending(session):
    import_products(session, PRODUCTS_FILE)
    assert cost_on(product(session, "LUM-USB"), date(2026, 11, 1)) is None


def test_manual_links_create_listing_before_orders(session):
    import_products(session, PRODUCTS_FILE)
    assert import_links(session, LINKS_FILE) == 1
    listing = session.scalar(select(ListingRow).where(ListingRow.external_id == "FONEX-PRETO"))
    assert listing.product.sku == "FONE-X-PT"
    assert listing.link_source == "manual"


def test_link_to_unknown_sku_fails(session):
    with pytest.raises(CatalogError, match="inexistente"):
        link_listing(session, "shopee", "X", "NAO-EXISTE")
