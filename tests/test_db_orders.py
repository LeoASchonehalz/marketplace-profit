from datetime import date
from decimal import Decimal

import pandas as pd
import pytest
from sqlalchemy import func, select

from conftest import LINKS_FILE, ML_FILE, PRODUCTS_FILE, SHOPEE_FILE
from sales_profit.adapters import get_adapter
from sales_profit.db.catalog import fill_pending_costs, import_links, import_products, link_listing
from sales_profit.db.orders import import_orders, load_listings, load_orders, load_products
from sales_profit.db.tables import ImportRow, OrderItemRow, OrderRow
from sales_profit.models import OrderStatus
from sales_profit.money import round_cents
from sales_profit.report import build_report

pytestmark = pytest.mark.db
D = Decimal
ML = get_adapter("mercadolivre")
SHOPEE = get_adapter("shopee")


def count(session, table):
    return session.scalar(select(func.count()).select_from(table))


def item_cost(session, marketplace, order_id, position=0):
    order = session.scalar(
        select(OrderRow).where(OrderRow.marketplace == marketplace, OrderRow.external_id == order_id)
    )
    return order.items[position].unit_cost_at_sale


def load_all(session):
    import_products(session, PRODUCTS_FILE)
    import_links(session, LINKS_FILE)
    import_orders(session, ML, ML_FILE)
    import_orders(session, SHOPEE, SHOPEE_FILE)
    session.commit()


def test_same_file_twice_does_not_duplicate(session):
    first = import_orders(session, SHOPEE, SHOPEE_FILE)
    second = import_orders(session, SHOPEE, SHOPEE_FILE)
    session.commit()
    assert first.new == 6
    assert (second.new, second.updated, second.unchanged) == (0, 0, 6)
    assert count(session, OrderRow) == 6
    assert count(session, OrderItemRow) == 7
    assert count(session, ImportRow) == 2


def test_changed_order_is_updated(session, tmp_path):
    import_orders(session, SHOPEE, SHOPEE_FILE)
    df = pd.read_excel(SHOPEE_FILE, dtype=str, keep_default_na=False)
    df.loc[0, "Status do pedido"] = "Cancelado"
    newer = tmp_path / "pedidos.xlsx"
    df.to_excel(newer, index=False)
    stats = import_orders(session, SHOPEE, newer)
    session.commit()
    assert (stats.new, stats.updated, stats.unchanged) == (0, 1, 5)
    order = session.scalar(select(OrderRow).where(OrderRow.external_id == "2611FICT01"))
    assert order.status is OrderStatus.CANCELLED
    assert len(order.items) == 1
    assert order.last_import.file_name == "pedidos.xlsx"


def test_item_gets_cost_of_sale_date(session, tmp_path):
    import_products(session, PRODUCTS_FILE)
    import_orders(session, ML, ML_FILE)
    # Cost of the mug changes after the sales: old sales keep 14.00.
    changed = tmp_path / "products.csv"
    changed.write_text("sku,nome,custo\nCAN-350,Caneca ceramica 350 ml,16.00\n", encoding="utf-8")
    import_products(session, changed, changes_from=date(2026, 12, 1))
    import_orders(session, ML, ML_FILE)
    session.commit()
    assert item_cost(session, "mercadolivre", "2000001001") == D("14.00")


def test_pending_cost_is_filled_when_cost_arrives(session, tmp_path):
    import_products(session, PRODUCTS_FILE)
    import_orders(session, ML, ML_FILE)
    assert item_cost(session, "mercadolivre", "2000001005") is None  # LUM-USB, no cost
    with_cost = tmp_path / "products.csv"
    with_cost.write_text("sku,nome,custo\nLUM-USB,Luminaria LED USB,22.00\n", encoding="utf-8")
    stats = import_products(session, with_cost)
    session.commit()
    assert stats.filled_items == 1
    assert item_cost(session, "mercadolivre", "2000001005") == D("22.00")


def test_manual_link_after_import_fills_cost(session):
    import_products(session, PRODUCTS_FILE)
    import_orders(session, SHOPEE, SHOPEE_FILE)
    assert item_cost(session, "shopee", "2611FICT02") is None  # FONEX-PRETO not linked yet
    link_listing(session, "shopee", "FONEX-PRETO", "FONE-X-PT")
    fill_pending_costs(session)
    session.commit()
    assert item_cost(session, "shopee", "2611FICT02") == D("62.00")


def test_no_personal_data_columns_in_database(session, db_engine):
    with db_engine.connect() as conn:
        columns = pd.read_sql("SELECT TABLE_NAME, COLUMN_NAME FROM information_schema.COLUMNS "
                              "WHERE TABLE_SCHEMA = DATABASE()", conn)
    names = " ".join(columns["COLUMN_NAME"].str.lower())
    for word in ("buyer", "cpf", "address", "phone", "comprador"):
        assert word not in names


def test_report_from_database_matches_expected_table(session):
    load_all(session)
    report = build_report(load_orders(session), load_listings(session), load_products(session), D("0.06"))
    pairs = {(k.id, m): s for (k, m), s in report.by_product_and_marketplace.items()}
    mug_ml = pairs[("CAN-350", "mercadolivre")]
    assert (mug_ml.units_sold, mug_ml.revenue, mug_ml.fees, mug_ml.shipping) == (5, D("199.50"), D("51.47"), D("5.62"))
    assert round_cents(mug_ml.profit) == D("60.44")
    assert round_cents(pairs[("FONE-X-PT", "shopee")].profit) == D("39.11")
    assert pairs[("LUM-USB", "shopee")].profit is None
