from decimal import Decimal

import pandas as pd
import pytest

from sales_profit.adapters import ADAPTERS, AdapterError, get_adapter
from sales_profit.adapters.base import allocate, drop_personal_data, read_table

D = Decimal


def test_allocate_keeps_exact_total():
    parts = allocate(D("26.88"), [D("39.90"), D("129.90")])
    assert parts == [D("6.32"), D("20.56")]
    assert sum(parts) == D("26.88")


def test_allocate_rounding_leftover():
    assert allocate(D("10.00"), [D(1)] * 3) == [D("3.34"), D("3.33"), D("3.33")]
    assert allocate(D("-10.00"), [D(1)] * 3) == [D("-3.34"), D("-3.33"), D("-3.33")]


def test_allocate_zero_weights_splits_equally():
    assert allocate(D("1.00"), [D(0), D(0)]) == [D("0.50"), D("0.50")]


def test_drop_personal_data_by_keyword():
    df = pd.DataFrame(columns=[
        "Nome do Comprador", "CPF", "Endereço de entrega", "Telefone", "CEP",
        "Nome de usuário (comprador)", "Nome do Produto", "cargo",
    ])
    assert list(drop_personal_data(df).columns) == ["Nome do Produto", "cargo"]


def test_read_table_finds_header_below_title_lines(tmp_path):
    path = tmp_path / "x.csv"
    path.write_text("DADOS FICTÍCIOS,\n,\nid,valor\n1,2\n", encoding="utf-8")
    df = read_table(path, anchor="id")
    assert list(df.columns) == ["id", "valor"]
    assert df.attrs["header_line"] == 3
    assert df.iloc[0]["valor"] == "2"


def test_read_table_renames_repeated_headers(tmp_path):
    path = tmp_path / "x.csv"
    path.write_text("id,Estado,Estado\n1,Entregue,SP\n", encoding="utf-8")
    assert list(read_table(path, anchor="id").columns) == ["id", "Estado", "Estado.1"]


def test_read_table_without_anchor(tmp_path):
    path = tmp_path / "x.csv"
    path.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(AdapterError, match="cabeçalho"):
        read_table(path, anchor="id")


def test_unknown_marketplace():
    with pytest.raises(AdapterError, match="disponíveis"):
        get_adapter("amazon")


def test_registered_adapters():
    assert sorted(ADAPTERS) == ["mercadolivre", "shopee"]
