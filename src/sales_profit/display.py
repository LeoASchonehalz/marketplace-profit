"""Turns a Report into text tables for the terminal (interface in Portuguese)."""

from decimal import Decimal

import pandas as pd

from .adapters import ADAPTERS
from .money import format_brl
from .report import Report, Summary

PENDING = "custo pendente"


def _profit_text(summary: Summary) -> str:
    if summary.profit is None:
        return PENDING
    text = format_brl(summary.profit)
    return f"{text} *" if summary.is_partial else text


def _margin_text(margin: Decimal | None) -> str:
    if margin is None:
        return "-"
    return f"{margin * 100:.1f}%".replace(".", ",")


def _row(summary: Summary) -> dict[str, str]:
    return {
        "Vendidos": str(summary.units_sold),
        "Faturamento": format_brl(summary.revenue),
        "Comissões": format_brl(summary.fees),
        "Frete": format_brl(summary.shipping),
        "Imposto": format_brl(summary.tax),
        "Ajustes": format_brl(summary.adjustments),
        "Custo": format_brl(summary.product_cost) if not summary.cost_pending else PENDING,
        "Lucro": _profit_text(summary),
        "Margem": _margin_text(summary.margin),
        "Devolvidos": str(summary.returned_units),
        "Perda devoluções": format_brl(-summary.returns_loss),
        "Cancelados": str(len(summary.cancelled_orders)),
    }


def _table(rows: list[dict[str, str]]) -> str:
    return pd.DataFrame(rows).to_string(index=False)


def _marketplace_label(name: str) -> str:
    adapter = ADAPTERS.get(name)
    return adapter.label if adapter else name


def render(report: Report) -> str:
    parts = []

    products = sorted(report.by_product.items(), key=lambda kv: (not kv[0].linked, kv[0].label))
    parts.append("LUCRO POR PRODUTO")
    parts.append(_table([{"Produto": k.label, **_row(s)} for k, s in products]))

    parts.append("\nLUCRO POR PRODUTO E PORTAL")
    pairs = sorted(report.by_product_and_marketplace.items(), key=lambda kv: (not kv[0][0].linked, kv[0][0].label, kv[0][1]))
    parts.append(_table([
        {"Produto": k.label, "Portal": _marketplace_label(m), **_row(s)} for (k, m), s in pairs
    ]))

    parts.append("\nLUCRO POR PORTAL")
    parts.append(_table([
        {"Portal": _marketplace_label(m), **_row(s)} for m, s in sorted(report.by_marketplace.items())
    ]))

    parts.append("\nTOTAL")
    parts.append(_table([_row(report.total)]))

    notes = [
        "",
        "Lucro = faturamento - comissões - frete - imposto - custo + ajustes - perda com devoluções.",
        f"'{PENDING}': produto sem custo cadastrado; o lucro não é calculado.",
        "'*': lucro parcial, soma apenas os itens com custo cadastrado.",
    ]
    if report.unlinked_listings:
        notes.append("\nAnúncios sem produto vinculado (adicione em links.csv):")
        notes += [
            f"  {_marketplace_label(l.marketplace)} | {l.external_id} | {l.title} | sku: {l.seller_sku or '-'}"
            for l in report.unlinked_listings
        ]
    parts.append("\n".join(notes))
    return "\n".join(parts)
