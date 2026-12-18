from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from conftest import ML_FILE
from sales_profit.adapters import AdapterError, get_adapter
from sales_profit.adapters.mercadolivre import parse_date, parse_status
from sales_profit.models import OrderStatus

D = Decimal
ML = get_adapter("mercadolivre")


@pytest.fixture(scope="module")
def orders():
    return {o.external_id: o for o in ML.load(ML_FILE).orders}


def test_parse_date():
    assert parse_date("3 de novembro de 2026 10:15 hs.") == date(2026, 11, 3)
    assert parse_date("1 de março de 2026 08:00 hs.") == date(2026, 3, 1)


@pytest.mark.parametrize(
    ("text", "status"),
    [
        ("Entregue", OrderStatus.COMPLETED),
        ("Cancelada pelo comprador", OrderStatus.CANCELLED),
        ("Devolução em andamento", OrderStatus.RETURNED),
        ("A caminho", OrderStatus.IN_PROGRESS),
        ("Pacote de 2 produtos", None),
    ],
)
def test_parse_status(text, status):
    assert parse_status(text) is status


def test_single_row_sale(orders):
    order = orders["2000001002"]
    item = order.items[0]
    assert order.order_date == date(2026, 11, 4)
    assert order.status is OrderStatus.COMPLETED
    assert (item.revenue, item.fees, item.seller_shipping) == (D("129.90"), D("15.59"), D("21.45"))
    assert item.adjustments == 0


def test_pack_values_are_split_among_children(orders):
    pack = orders["2000001006"]
    mug, headphone = pack.items
    assert (mug.listing_external_id, headphone.listing_external_id) == ("MLB100001", "MLB100002")
    assert (mug.revenue, headphone.revenue) == (D("39.90"), D("129.90"))
    assert (mug.fees, headphone.fees) == (D("6.32"), D("20.56"))
    assert (mug.seller_shipping, headphone.seller_shipping) == (D("5.62"), D("18.28"))


def test_cancelled_sale(orders):
    assert orders["2000001004"].status is OrderStatus.CANCELLED


def test_total_difference_becomes_adjustment(tmp_path):
    df = pd.read_excel(ML_FILE, sheet_name="Vendas BR", header=None, dtype=str, keep_default_na=False)
    # Sale 2000001001: total 28.61 -> 25.61, an unexplained -3.00.
    df.iloc[6, 9] = "25.61"
    path = tmp_path / "vendas.xlsx"
    df.to_excel(path, sheet_name="Vendas BR", header=False, index=False)
    order = next(o for o in ML.load(path).orders if o.external_id == "2000001001")
    assert order.items[0].adjustments == D("-3.00")


def test_status_column_found_when_header_is_repeated(tmp_path):
    df = pd.read_excel(ML_FILE, sheet_name="Vendas BR", header=None, dtype=str, keep_default_na=False)
    df.insert(2, "uf", ["", "", "", "", "", "Estado"] + ["SP"] * (len(df) - 6))
    path = tmp_path / "vendas.xlsx"
    df.to_excel(path, sheet_name="Vendas BR", header=False, index=False)
    assert len(ML.load(path).orders) == 6


def test_unknown_status_reports_line(tmp_path):
    df = pd.read_excel(ML_FILE, sheet_name="Vendas BR", header=None, dtype=str, keep_default_na=False)
    df.iloc[7, 2] = "Extraviada"
    path = tmp_path / "vendas.xlsx"
    df.to_excel(path, sheet_name="Vendas BR", header=False, index=False)
    with pytest.raises(AdapterError, match="linha 8.*Extraviada"):
        ML.load(path)


def test_missing_column_is_reported(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("N.º de venda,Estado\n1,Entregue\n", encoding="utf-8")
    with pytest.raises(AdapterError, match="colunas ausentes"):
        ML.load(path)


def test_wrong_sheet_is_a_friendly_error(sample_dir):
    with pytest.raises(AdapterError, match="Vendas BR"):
        ML.load(sample_dir / "shopee_pedidos_ficticio.xlsx")
