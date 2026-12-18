from dataclasses import asdict
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from sales_profit.adapters import ADAPTERS, AdapterError, get_adapter
from sales_profit.adapters.base import drop_personal_data
from sales_profit.models import OrderStatus

PERSONAL_VALUES = ("Fulano Teste", "Beltrana Teste", "000.000.000-00", "(00) 0000-0000", "Rua Fictícia")


def test_shopee_sample(sample_dir):
    parsed = get_adapter("shopee").load(sample_dir / "shopee_pedidos.csv")
    orders = {o.external_id: o for o in parsed.orders}
    assert len(orders) == 5
    two_items = orders["SP1002"]
    assert two_items.order_date == date(2026, 12, 3)
    assert len(two_items.items) == 2
    assert two_items.items[0].unit_price == Decimal("79.90")
    assert two_items.items[0].seller_shipping == Decimal("4.50")
    assert orders["SP1003"].status is OrderStatus.CANCELLED
    assert orders["SP1004"].status is OrderStatus.RETURNED
    assert orders["SP1005"].status is OrderStatus.IN_PROGRESS
    assert {l.external_id for l in parsed.listings} == {"SH-11", "SH-12", "SH-14"}


def test_mercadolivre_sample(sample_dir):
    parsed = get_adapter("mercadolivre").load(sample_dir / "mercadolivre_vendas.csv")
    orders = {o.external_id: o for o in parsed.orders}
    assert orders["ML5001"].items[0].quantity == 3
    assert orders["ML5001"].items[0].commission == Decimal("21.06")
    listing = next(l for l in parsed.listings if l.external_id == "MLB900003")
    assert listing.seller_sku is None


@pytest.mark.parametrize(
    ("name", "file"), [("shopee", "shopee_pedidos.csv"), ("mercadolivre", "mercadolivre_vendas.csv")]
)
def test_no_personal_data_survives(sample_dir, name, file):
    parsed = get_adapter(name).load(sample_dir / file)
    dumped = repr([asdict(o) for o in parsed.orders]) + repr([asdict(l) for l in parsed.listings])
    for value in PERSONAL_VALUES:
        assert value not in dumped


def test_drop_personal_data_by_keyword():
    df = pd.DataFrame(columns=["Nome do Comprador", "CPF", "Endereço de entrega", "Telefone", "CEP", "preco", "cargo"])
    assert list(drop_personal_data(df).columns) == ["preco", "cargo"]


def test_missing_column_is_reported(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("venda_id,estado\nML1,Entregue\n", encoding="utf-8")
    with pytest.raises(AdapterError, match="colunas ausentes"):
        get_adapter("mercadolivre").load(path)


def test_unknown_status_reports_line(tmp_path, sample_dir):
    text = (sample_dir / "mercadolivre_vendas.csv").read_text(encoding="utf-8")
    path = tmp_path / "status.csv"
    path.write_text(text.replace("ML5002,Entregue", "ML5002,Extraviada"), encoding="utf-8")
    with pytest.raises(AdapterError, match="linha 3.*Extraviada"):
        get_adapter("mercadolivre").load(path)


def test_reads_xlsx(tmp_path, sample_dir):
    df = pd.read_csv(sample_dir / "mercadolivre_vendas.csv", dtype=str, keep_default_na=False)
    path = tmp_path / "vendas.xlsx"
    df.to_excel(path, index=False)
    parsed = get_adapter("mercadolivre").load(path)
    assert len(parsed.orders) == 5


def test_unknown_marketplace():
    with pytest.raises(AdapterError, match="disponíveis"):
        get_adapter("amazon")


def test_every_adapter_has_unique_name():
    assert sorted(ADAPTERS) == ["mercadolivre", "shopee"]
