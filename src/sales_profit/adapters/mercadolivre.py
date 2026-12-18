"""Mercado Livre adapter: "Vendas" export (.xlsx, sheet "Vendas BR").

Column names come from docs/formatos-marketplaces.md (research of
2026-12-18). Items marked [B] or [C] there must be confirmed with a real
export before trusting the numbers.

Format details handled here:
- title lines above the header: the header is found by the "N.º de venda" column;
- packs: a "Pacote de N produtos" row holds the money values, and the child
  rows below it (same sale number) hold SKU and units. Values are split
  among the children by unit price x units [B];
- seller shipping = shipping income + shipping fees + declared-size cost
  (the columns are negative when the seller pays);
- "Total" is checked against the sum of the other columns, and any
  difference is kept as an adjustment instead of being ignored.
"""

import re
import unicodedata
from datetime import date
from decimal import Decimal
from pathlib import Path

import pandas as pd

from ..models import Listing, Order, OrderItem, OrderStatus
from ..money import ZERO, parse_money
from .base import (
    AdapterError, MarketplaceAdapter, ParsedFile, allocate, money_or_zero,
    read_table, require_columns,
)

SHEET = "Vendas BR"  # [B]
SALE_ID = "N.º de venda"
DATE = "Data da venda"
UNITS = "Unidades"
REVENUE = "Receita por produtos (BRL)"
FEES = "Tarifa de venda e impostos (BRL)"
SHIPPING_INCOME = "Receita por envio (BRL)"
SHIPPING_FEES = "Tarifas de envio (BRL)"
SHIPPING_DECLARED = "Custo de envio com base nas medidas e peso declarados"  # [B], optional
CANCELLATIONS = "Cancelamentos e reembolsos (BRL)"
TOTAL = "Total (BRL)"
SKU = "SKU"
LISTING_ID = "# de anúncio"
TITLE = "Título do anúncio"
VARIATION = "Variação"  # optional
UNIT_PRICE = "Preço unitário de venda do anúncio (BRL)"

REQUIRED = [
    SALE_ID, DATE, UNITS, REVENUE, FEES, SHIPPING_INCOME, SHIPPING_FEES,
    CANCELLATIONS, TOTAL, SKU, LISTING_ID, TITLE, UNIT_PRICE,
]

# The status column is "Estado", but the buyer's state (UF) may also be
# called "Estado", and older files use "Status" [C]. The adapter picks the
# candidate whose values look like order statuses.
STATUS_CANDIDATES = ("Estado", "Estado.1", "Estado.2", "Status")

MONTHS = {
    "janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6,
    "julho": 7, "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12,
}
PACK = re.compile(r"^pacote de \d+ produtos?$")
COMPLETED = {"entregue", "venda entregue"}
IN_PROGRESS = {"a caminho", "pronta para enviar", "etiqueta impressa", "aguardando envio", "em preparacao"}  # [C]


def _plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower().strip()


def parse_status(text: str) -> OrderStatus | None:
    """Return the status, or None for a pack header row."""
    t = _plain(text)
    if PACK.match(t):
        return None
    if "cancelad" in t:
        return OrderStatus.CANCELLED
    if "devolu" in t or "reembols" in t:
        return OrderStatus.RETURNED
    if t in COMPLETED:
        return OrderStatus.COMPLETED
    if t in IN_PROGRESS:
        return OrderStatus.IN_PROGRESS
    raise ValueError(f"status desconhecido: {text!r}")


def parse_date(text: str) -> date:
    """'3 de novembro de 2026 10:15 hs.' -> date(2026, 11, 3)."""
    match = re.match(r"(\d{1,2}) de (\w+) de (\d{4})", _plain(text))
    if not match or match.group(2) not in MONTHS:
        raise ValueError(f"data inválida: {text!r}")
    day, month, year = match.groups()
    return date(int(year), MONTHS[month], int(day))


def _status_column(df: pd.DataFrame) -> str:
    def score(column: str) -> int:
        ok = 0
        for value in df[column]:
            try:
                parse_status(value)
                ok += 1
            except ValueError:
                pass
        return ok

    candidates = [c for c in STATUS_CANDIDATES if c in df.columns]
    if not candidates:
        raise AdapterError("Mercado Livre: coluna de status (Estado) não encontrada")
    return max(candidates, key=score)


class MercadoLivreAdapter(MarketplaceAdapter):
    name = "mercadolivre"
    label = "Mercado Livre"

    def read(self, path: Path) -> pd.DataFrame:
        sheet = SHEET if path.suffix.lower() in (".xlsx", ".xls") else 0
        return read_table(path, anchor=SALE_ID, sheet=sheet)

    def parse(self, df: pd.DataFrame) -> ParsedFile:
        require_columns(df, REQUIRED, self.label)
        status_column = _status_column(df)
        first_line = df.attrs.get("header_line", 1) + 1

        groups: dict[str, list[tuple[int, pd.Series]]] = {}
        for index, row in df.iterrows():
            sale_id = row[SALE_ID].strip()
            if sale_id:
                groups.setdefault(sale_id, []).append((first_line + index, row))

        orders, listings = [], {}
        for sale_id, rows in groups.items():
            line = rows[0][0]
            try:
                order, order_listings = self._parse_sale(sale_id, rows, status_column)
            except (ValueError, KeyError) as error:
                raise AdapterError(f"{self.label}, linha {line}: {error}") from error
            orders.append(order)
            for listing in order_listings:
                listings.setdefault(listing.external_id, listing)
        return ParsedFile(tuple(orders), tuple(listings.values()))

    def _parse_sale(self, sale_id, rows, status_column):
        headers = [row for _, row in rows if parse_status(row[status_column]) is None]
        if len(headers) > 1:
            raise ValueError(f"venda {sale_id} tem mais de uma linha de pacote")

        if headers:
            # Pack: money values on the header row, products on the children.
            values = headers[0]
            children = [row for _, row in rows if parse_status(row[status_column]) is not None]
            if not children:
                raise ValueError(f"pacote {sale_id} sem produtos")
            weights = [parse_money(r[UNIT_PRICE]) * int(r[UNITS]) for r in children]
            revenue, fees, shipping, adjustment = (
                allocate(total, weights) for total in self._money(values)
            )
        else:
            children = [row for _, row in rows]
            per_row = [self._money(r) for r in children]
            revenue, fees, shipping, adjustment = (list(column) for column in zip(*per_row))

        items, listings = [], []
        for i, row in enumerate(children):
            listing_id = row[LISTING_ID].strip()
            items.append(OrderItem(
                listing_external_id=listing_id,
                quantity=int(row[UNITS]),
                revenue=revenue[i],
                fees=fees[i],
                seller_shipping=shipping[i],
                adjustments=adjustment[i],
                status=parse_status(row[status_column]),
            ))
            title = row[TITLE].strip()
            variation = row.get(VARIATION, "").strip()
            listings.append(Listing(
                self.name, listing_id, f"{title} - {variation}" if variation else title,
                seller_sku=row[SKU].strip() or None,
            ))

        order = Order(self.name, sale_id, parse_date(rows[0][1][DATE]), items[0].status, tuple(items))
        return order, listings

    @staticmethod
    def _money(row: pd.Series) -> tuple[Decimal, Decimal, Decimal, Decimal]:
        """Return (revenue, fees, seller shipping, adjustment) of a row.

        The file uses negative numbers for what the seller pays; the common
        model uses positive costs.
        """
        revenue = money_or_zero(row[REVENUE])
        fees = money_or_zero(row[FEES])
        shipping = (
            money_or_zero(row[SHIPPING_INCOME])
            + money_or_zero(row[SHIPPING_FEES])
            + money_or_zero(row.get(SHIPPING_DECLARED, ""))
        )
        cancellations = money_or_zero(row[CANCELLATIONS])
        adjustment = money_or_zero(row[TOTAL]) - (revenue + fees + shipping + cancellations)
        return revenue, -fees, -shipping, adjustment if adjustment != ZERO else ZERO
