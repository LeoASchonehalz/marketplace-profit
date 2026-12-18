from dataclasses import asdict

import pandas as pd
import pytest

from conftest import ML_FILE, SHOPEE_FILE
from sales_profit.adapters import get_adapter

PERSONAL = {
    "Nome do comprador": "Fulano Teste",
    "CPF": "000.000.000-00",
    "Endereço": "Rua Fictícia, 1",
    "Telefone": "(00) 0000-0000",
}


def with_personal_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for column, value in PERSONAL.items():
        df[column] = value
    return df


@pytest.mark.parametrize("name", ["shopee", "mercadolivre"])
def test_personal_data_is_dropped(tmp_path, name):
    if name == "shopee":
        df = with_personal_columns(pd.read_excel(SHOPEE_FILE, dtype=str, keep_default_na=False))
        path = tmp_path / "pedidos.xlsx"
        df.to_excel(path, index=False)
    else:
        df = pd.read_excel(ML_FILE, sheet_name="Vendas BR", header=5, dtype=str, keep_default_na=False)
        path = tmp_path / "vendas.xlsx"
        with_personal_columns(df).to_excel(path, sheet_name="Vendas BR", index=False)

    parsed = get_adapter(name).load(path)
    dumped = repr([asdict(o) for o in parsed.orders]) + repr([asdict(l) for l in parsed.listings])
    for value in PERSONAL.values():
        assert value not in dumped
