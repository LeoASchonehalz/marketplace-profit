from conftest import LINKS_FILE, ML_FILE, PRODUCTS_FILE, SHOPEE_FILE
from sales_profit.cli import main


def args(*extra):
    return [
        "--products", str(PRODUCTS_FILE),
        "--links", str(LINKS_FILE),
        "--orders", "mercadolivre", str(ML_FILE),
        "--orders", "shopee", str(SHOPEE_FILE),
        *extra,
    ]


def test_report_output(capsys):
    assert main(args()) == 0
    out = capsys.readouterr().out
    assert "LUCRO POR PRODUTO E PORTAL" in out
    assert "custo pendente" in out
    assert "R$ 60,44" in out  # mug on Mercado Livre


def test_tax_rate_option(capsys):
    assert main(args("--tax-rate", "0")) == 0
    # mug on Mercado Livre without tax: 60.44 + 11.97
    assert "R$ 72,41" in capsys.readouterr().out


def test_duplicate_file_is_ignored(capsys):
    assert main(args("--orders", "shopee", str(SHOPEE_FILE))) == 0
    assert "6 repetidos ignorados" in capsys.readouterr().err


def test_friendly_error(tmp_path, capsys):
    assert main(args("--orders", "amazon", str(tmp_path / "x.csv"))) == 1
    assert "marketplace desconhecido" in capsys.readouterr().err
