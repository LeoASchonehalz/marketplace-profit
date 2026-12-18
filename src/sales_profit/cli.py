"""Command line entry point.

Example:
    python -m sales_profit --products data/sample/products.csv \
        --links data/sample/links.csv \
        --orders shopee data/sample/shopee_pedidos.csv \
        --orders mercadolivre data/sample/mercadolivre_vendas.csv
"""

import argparse
import sys
from datetime import date
from decimal import Decimal, InvalidOperation

from .adapters import ADAPTERS, AdapterError, get_adapter
from .catalog import CatalogError, apply_current_costs, link_listings, load_links, load_products
from .display import render
from .importer import OrderBook
from .report import build_report

DEFAULT_TAX_PERCENT = "6"


def _percent(text: str) -> Decimal:
    try:
        value = Decimal(text.replace(",", ".")) / 100
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"alíquota inválida: {text!r}") from None
    if not 0 <= value < 1:
        raise argparse.ArgumentTypeError("a alíquota deve estar entre 0 e 100")
    return value


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sales_profit", description="Mostra o lucro real por produto e por portal."
    )
    parser.add_argument("--products", required=True, help="CSV de produtos: sku,nome,custo")
    parser.add_argument("--links", help="CSV de vínculos manuais: marketplace,anuncio_id,sku")
    parser.add_argument(
        "--orders", nargs=2, action="append", required=True, metavar=("PORTAL", "ARQUIVO"),
        help=f"planilha de pedidos; pode repetir. Portais: {', '.join(sorted(ADAPTERS))}",
    )
    parser.add_argument(
        "--tax-rate", type=_percent, default=_percent(DEFAULT_TAX_PERCENT),
        help=f"alíquota de imposto em %% sobre o faturamento (padrão {DEFAULT_TAX_PERCENT})",
    )
    parser.add_argument("--start", type=date.fromisoformat, help="data inicial AAAA-MM-DD")
    parser.add_argument("--end", type=date.fromisoformat, help="data final AAAA-MM-DD")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        products = load_products(args.products)
        book = OrderBook()
        for marketplace, path in args.orders:
            stats = book.add(get_adapter(marketplace).load(path))
            print(
                f"{path}: {stats.new} pedidos novos, {stats.updated} atualizados, "
                f"{stats.unchanged} repetidos ignorados",
                file=sys.stderr,
            )
        linked = link_listings(list(book.listings.values()), products, load_links(args.links))
        listings = {(l.marketplace, l.external_id): l for l in linked}
        orders = apply_current_costs(list(book.orders.values()), listings, products)
        report = build_report(orders, listings, products, args.tax_rate, args.start, args.end)
    except (AdapterError, CatalogError, FileNotFoundError) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1
    print(render(report))
    return 0
