from pathlib import Path

import pytest

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "data" / "sample"
ML_FILE = SAMPLE_DIR / "ml_vendas_ficticio.xlsx"
SHOPEE_FILE = SAMPLE_DIR / "shopee_pedidos_ficticio.xlsx"
PRODUCTS_FILE = SAMPLE_DIR / "custos_ficticio.csv"
LINKS_FILE = SAMPLE_DIR / "links.csv"


@pytest.fixture
def sample_dir() -> Path:
    return SAMPLE_DIR
