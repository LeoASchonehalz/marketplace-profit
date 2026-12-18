"""Command line interface (commands and messages in Portuguese).

Database mode (phase 2):
    python -m sales_profit banco-atualizar
    python -m sales_profit importar-produtos data/sample/custos_ficticio.csv
    python -m sales_profit importar-vinculos data/sample/links.csv
    python -m sales_profit importar-pedidos mercadolivre data/sample/ml_vendas_ficticio.xlsx
    python -m sales_profit vincular shopee FONEX-PRETO FONE-X-PT
    python -m sales_profit relatorio --start 2026-11-01 --end 2026-11-30

File mode (phase 1, no database):
    python -m sales_profit relatorio-arquivos --products ... --orders PORTAL ARQUIVO ...
"""

import argparse
import sys
from contextlib import contextmanager
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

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


def _add_report_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--tax-rate", type=_percent, default=_percent(DEFAULT_TAX_PERCENT),
        help=f"alíquota de imposto em %% sobre o faturamento (padrão {DEFAULT_TAX_PERCENT})",
    )
    parser.add_argument("--start", type=date.fromisoformat, help="data inicial AAAA-MM-DD")
    parser.add_argument("--end", type=date.fromisoformat, help="data final AAAA-MM-DD")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sales_profit", description="Mostra o lucro real por produto e por portal."
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMANDO")
    portals = ", ".join(sorted(ADAPTERS))

    commands.add_parser("banco-atualizar", help="cria ou atualiza as tabelas do banco")

    p = commands.add_parser("importar-produtos", help="importa produtos e custos (sku,nome,custo)")
    p.add_argument("arquivo")
    p.add_argument(
        "--vigencia", type=date.fromisoformat,
        help="data a partir da qual custos alterados valem (padrão: hoje). "
             "O primeiro custo de um produto vale para todas as vendas.",
    )

    p = commands.add_parser("importar-vinculos", help="importa vínculos manuais (marketplace,anuncio_id,sku)")
    p.add_argument("arquivo")

    p = commands.add_parser("vincular", help="vincula um anúncio a um produto")
    p.add_argument("portal", help=portals)
    p.add_argument("anuncio")
    p.add_argument("sku")

    p = commands.add_parser("importar-pedidos", help="importa planilhas de pedidos sem duplicar")
    p.add_argument("portal", help=portals)
    p.add_argument("arquivos", nargs="+")

    p = commands.add_parser("relatorio", help="relatório de lucro a partir do banco")
    _add_report_options(p)

    p = commands.add_parser("relatorio-arquivos", help="relatório direto das planilhas, sem banco")
    p.add_argument("--products", required=True, help="CSV de produtos: sku,nome,custo")
    p.add_argument("--links", help="CSV de vínculos manuais: marketplace,anuncio_id,sku")
    p.add_argument(
        "--orders", nargs=2, action="append", required=True, metavar=("PORTAL", "ARQUIVO"),
        help=f"planilha de pedidos; pode repetir. Portais: {portals}",
    )
    _add_report_options(p)
    return parser


@contextmanager
def _session():
    from .db.connection import make_engine, make_session_factory

    engine = make_engine()
    try:
        with make_session_factory(engine).begin() as session:  # commits, or rolls back on error
            yield session
    finally:
        engine.dispose()


def _stats_line(name: str, stats) -> str:
    return f"{name}: {stats.new} pedidos novos, {stats.updated} atualizados, {stats.unchanged} repetidos ignorados"


def _upgrade_database() -> None:
    from alembic import command
    from alembic.config import Config

    if not Path("alembic.ini").exists():
        raise CatalogError("rode este comando na pasta do projeto (onde está o alembic.ini)")
    command.upgrade(Config("alembic.ini"), "head")
    print("Banco atualizado.")


def _run(args: argparse.Namespace) -> None:
    if args.command == "banco-atualizar":
        _upgrade_database()
        return

    if args.command == "relatorio-arquivos":
        products = load_products(args.products)
        book = OrderBook()
        for marketplace, path in args.orders:
            print(_stats_line(path, book.add(get_adapter(marketplace).load(path))), file=sys.stderr)
        linked = link_listings(list(book.listings.values()), products, load_links(args.links))
        listings = {(l.marketplace, l.external_id): l for l in linked}
        orders = apply_current_costs(list(book.orders.values()), listings, products)
        print(render(build_report(orders, listings, products, args.tax_rate, args.start, args.end)))
        return

    from .db import catalog as db_catalog
    from .db import orders as db_orders

    with _session() as session:
        if args.command == "importar-produtos":
            s = db_catalog.import_products(session, args.arquivo, args.vigencia)
            print(
                f"{s.new_products} produtos novos, {s.cost_changes} custos alterados, "
                f"{s.pending_costs} sem custo, {s.linked_listings} anúncios vinculados por SKU, "
                f"{s.filled_items} itens de pedido receberam custo"
            )
        elif args.command == "importar-vinculos":
            print(f"{db_catalog.import_links(session, args.arquivo)} vínculos importados")
        elif args.command == "vincular":
            get_adapter(args.portal)
            db_catalog.link_listing(session, args.portal, args.anuncio, args.sku)
            filled = db_catalog.fill_pending_costs(session)
            print(f"Anúncio vinculado. {filled} itens de pedido receberam custo.")
        elif args.command == "importar-pedidos":
            adapter = get_adapter(args.portal)
            for path in args.arquivos:
                print(_stats_line(path, db_orders.import_orders(session, adapter, path)))
        elif args.command == "relatorio":
            report = build_report(
                db_orders.load_orders(session), db_orders.load_listings(session),
                db_orders.load_products(session), args.tax_rate, args.start, args.end,
            )
            print(render(report))


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        _run(args)
    except (AdapterError, CatalogError, FileNotFoundError) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1
    except SQLAlchemyError as error:
        print(f"Erro no banco de dados: {getattr(error, 'orig', None) or error}", file=sys.stderr)
        print("Confira se o MySQL está rodando (docker compose up -d) e a variável DATABASE_URL.", file=sys.stderr)
        return 1
    return 0
