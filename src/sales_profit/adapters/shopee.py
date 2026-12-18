"""Shopee adapter: orders export ("Order.all...xlsx").

Column names come from docs/formatos-marketplaces.md (research of
2026-12-18). Items marked [B] or [C] there must be confirmed with a real
export before trusting the numbers.

Format details handled here:
- each row is one item; an order is the set of rows with the same ID;
- revenue is "Subtotal do produto", never "Valor Total" (order total);
- fee columns are order values repeated on every row of the order [C]:
  they are read once and split among the items by subtotal;
- "Status da Devolução / Reembolso" marks a single returned item [C];
- Shopee gives the commission back on a refund (confirmed by the seller,
  2026-12-18), so a refunded item has no commission; other fees still count;
- the file has no seller shipping column, so shipping is zero for now.

Later: fees will come from the "Minha Renda" report (net fees actually
charged), joined by order ID.
"""

import unicodedata
from datetime import datetime
from pathlib import Path

import pandas as pd

from ..models import Listing, Order, OrderItem, OrderStatus
from ..money import ZERO
from .base import (
    AdapterError, MarketplaceAdapter, ParsedFile, allocate, money_or_zero,
    read_table, require_columns,
)

ORDER_ID = "ID do pedido"
STATUS = "Status do pedido"
RETURN_STATUS = "Status da Devolução / Reembolso"  # [C], optional
DATE = "Data de criação do pedido"
PRODUCT_NAME = "Nome do Produto"
VARIATION_NAME = "Nome da variação"  # optional
SKU = "Número de referência SKU"  # variation SKU: the one to use
PARENT_SKU = "Nº de referência do SKU principal"  # may be empty, optional
QUANTITY = "Quantidade"
SUBTOTAL = "Subtotal do produto"
# Order-level costs for the seller, repeated on each row [C].
COMMISSION = "Taxa de comissão"
OTHER_FEES = ("Taxa de serviço", "Taxa de transação", "Cupom do vendedor")

REQUIRED = [ORDER_ID, STATUS, DATE, PRODUCT_NAME, SKU, QUANTITY, SUBTOTAL, COMMISSION, *OTHER_FEES]
DATE_FORMAT = "%Y-%m-%d %H:%M"  # [B]

STATUSES = {  # [B]
    "concluido": OrderStatus.COMPLETED,
    "enviado": OrderStatus.IN_PROGRESS,
    "a enviar": OrderStatus.IN_PROGRESS,
    "cancelado": OrderStatus.CANCELLED,
    "nao pago": OrderStatus.CANCELLED,
}


def _plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower().strip()


def parse_status(text: str) -> OrderStatus:
    try:
        return STATUSES[_plain(text)]
    except KeyError:
        raise ValueError(f"status desconhecido: {text!r}") from None


def parse_return_status(text: str) -> OrderStatus | None:
    """'Reembolso aprovado' -> RETURNED; empty or rejected -> None. [C]"""
    t = _plain(text)
    if not t or "rejeitad" in t or "cancelad" in t:
        return None
    if "aprovad" in t or t in {"devolvido", "reembolsado"}:
        return OrderStatus.RETURNED
    raise ValueError(f"status de devolução desconhecido: {text!r}")


class ShopeeAdapter(MarketplaceAdapter):
    name = "shopee"
    label = "Shopee"

    def read(self, path: Path) -> pd.DataFrame:
        return read_table(path, anchor=ORDER_ID)

    def parse(self, df: pd.DataFrame) -> ParsedFile:
        require_columns(df, REQUIRED, self.label)
        first_line = df.attrs.get("header_line", 1) + 1

        groups: dict[str, list[tuple[int, pd.Series]]] = {}
        for index, row in df.iterrows():
            order_id = row[ORDER_ID].strip()
            if order_id:
                groups.setdefault(order_id, []).append((first_line + index, row))

        orders, listings = [], {}
        for order_id, rows in groups.items():
            try:
                order, order_listings = self._parse_order(order_id, [row for _, row in rows])
            except (ValueError, KeyError) as error:
                raise AdapterError(f"{self.label}, linha {rows[0][0]}: {error}") from error
            orders.append(order)
            for listing in order_listings:
                listings.setdefault(listing.external_id, listing)
        return ParsedFile(tuple(orders), tuple(listings.values()))

    def _parse_order(self, order_id: str, rows: list[pd.Series]):
        first = rows[0]
        subtotals = [money_or_zero(r[SUBTOTAL]) for r in rows]
        commissions = allocate(money_or_zero(first[COMMISSION]), subtotals)
        other_fees = allocate(sum((money_or_zero(first[c]) for c in OTHER_FEES), ZERO), subtotals)

        items, listings = [], []
        for row, subtotal, commission, other in zip(rows, subtotals, commissions, other_fees):
            status = parse_return_status(row.get(RETURN_STATUS, ""))
            refunded = status is OrderStatus.RETURNED
            sku = row[SKU].strip() or row.get(PARENT_SKU, "").strip()
            title = row[PRODUCT_NAME].strip()
            variation = row.get(VARIATION_NAME, "").strip()
            full_title = f"{title} - {variation}" if variation else title
            # The orders export has no listing ID, so the SKU identifies the
            # listing; without SKU, the product name does.
            listing_id = sku or full_title
            items.append(OrderItem(
                listing_external_id=listing_id,
                quantity=int(row[QUANTITY]),
                revenue=subtotal,
                fees=other if refunded else commission + other,
                seller_shipping=ZERO,
                status=status,
            ))
            listings.append(Listing(self.name, listing_id, full_title, seller_sku=sku or None))

        order_date = datetime.strptime(first[DATE].strip(), DATE_FORMAT).date()
        return Order(self.name, order_id, order_date, parse_status(first[STATUS]), tuple(items)), listings
