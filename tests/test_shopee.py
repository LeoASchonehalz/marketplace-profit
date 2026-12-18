from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from conftest import SHOPEE_FILE
from sales_profit.adapters import AdapterError, get_adapter
from sales_profit.adapters.shopee import parse_return_status
from sales_profit.models import OrderStatus

D = Decimal
SHOPEE = get_adapter("shopee")


@pytest.fixture(scope="module")
def parsed():
    return SHOPEE.load(SHOPEE_FILE)


@pytest.fixture(scope="module")
def orders(parsed):
    return {o.external_id: o for o in parsed.orders}


def test_rows_are_grouped_by_order(orders):
    assert len(orders) == 6
    assert len(orders["2611FICT03"].items) == 2


def test_revenue_is_product_subtotal(orders):
    order = orders["2611FICT01"]
    assert order.order_date == date(2026, 11, 2)
    assert order.items[0].revenue == D("85.80")
    assert order.items[0].fees == D("26.16")  # commission 17.16 + service 9.00


def test_repeated_order_fees_are_counted_once(orders):
    mug, headphone = orders["2611FICT03"].items
    # Order fees 28.17 + 24.50 = 52.67, split by subtotal 42.90 / 139.90.
    assert (mug.fees, headphone.fees) == (D("12.36"), D("40.31"))


def test_item_return_gets_commission_back(orders):
    item = orders["2611FICT05"].items[0]
    assert orders["2611FICT05"].status is OrderStatus.COMPLETED
    assert item.status is OrderStatus.RETURNED
    assert item.fees == D("20.00")  # service fee only; commission 19.59 refunded
    assert orders["2611FICT04"].status is OrderStatus.CANCELLED


def test_listing_uses_variation_sku(parsed):
    listing = next(l for l in parsed.listings if l.external_id == "FONEX-PRETO")
    assert listing.seller_sku == "FONEX-PRETO"
    assert listing.title == "Fone Sem Fio X Bluetooth - Preto"


@pytest.mark.parametrize(
    ("text", "status"),
    [("", None), ("Reembolso aprovado", OrderStatus.RETURNED), ("Solicitação rejeitada", None)],
)
def test_parse_return_status(text, status):
    assert parse_return_status(text) is status


def test_unknown_status_reports_line(tmp_path):
    df = pd.read_excel(SHOPEE_FILE, dtype=str, keep_default_na=False)
    df.loc[1, "Status do pedido"] = "Perdido"
    path = tmp_path / "pedidos.xlsx"
    df.to_excel(path, index=False)
    with pytest.raises(AdapterError, match="linha 3.*Perdido"):
        SHOPEE.load(path)
