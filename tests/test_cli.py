from sales_profit.cli import main


def args(sample_dir, *extra):
    return [
        "--products", str(sample_dir / "products.csv"),
        "--links", str(sample_dir / "links.csv"),
        "--orders", "shopee", str(sample_dir / "shopee_pedidos.csv"),
        "--orders", "mercadolivre", str(sample_dir / "mercadolivre_vendas.csv"),
        *extra,
    ]


def test_report_output(sample_dir, capsys):
    assert main(args(sample_dir)) == 0
    out = capsys.readouterr().out
    assert "LUCRO POR PRODUTO E PORTAL" in out
    assert "custo pendente" in out
    assert "R$ 51,18" in out  # mug on Mercado Livre
    assert "MLB900005" in out
    assert "Fulano" not in out


def test_tax_rate_option(sample_dir, capsys):
    assert main(args(sample_dir, "--tax-rate", "0")) == 0
    # mug on Mercado Livre without tax: 51.18 + 9.36
    assert "R$ 60,54" in capsys.readouterr().out


def test_duplicate_file_is_ignored(sample_dir, capsys):
    argv = args(sample_dir, "--orders", "shopee", str(sample_dir / "shopee_pedidos.csv"))
    assert main(argv) == 0
    assert "5 repetidos ignorados" in capsys.readouterr().err


def test_friendly_error(sample_dir, tmp_path, capsys):
    assert main(args(sample_dir, "--orders", "amazon", str(tmp_path / "x.csv"))) == 1
    assert "marketplace desconhecido" in capsys.readouterr().err
