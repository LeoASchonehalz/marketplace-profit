import pytest

from conftest import LINKS_FILE, ML_FILE, PRODUCTS_FILE, SHOPEE_FILE, TEST_DATABASE_URL
from sales_profit.cli import main


def args(*extra):
    return [
        "relatorio-arquivos",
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


@pytest.mark.db
def test_database_commands(session, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    assert main(["importar-produtos", str(PRODUCTS_FILE)]) == 0
    assert main(["importar-pedidos", "mercadolivre", str(ML_FILE)]) == 0
    assert main(["importar-pedidos", "shopee", str(SHOPEE_FILE), str(SHOPEE_FILE)]) == 0
    assert main(["vincular", "shopee", "FONEX-PRETO", "FONE-X-PT"]) == 0
    out = capsys.readouterr().out
    assert "6 repetidos ignorados" in out
    assert "itens de pedido receberam custo" in out

    assert main(["relatorio", "--start", "2026-11-01", "--end", "2026-11-30"]) == 0
    out = capsys.readouterr().out
    assert "R$ 60,44" in out
    assert "Sem vínculo" not in out


def test_database_unreachable(monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", "mysql+pymysql://x:x@127.0.0.1:1/x")
    assert main(["relatorio"]) == 1
    assert "docker compose up -d" in capsys.readouterr().err
