"""Interface shared by every marketplace adapter.

Each adapter reads one export file and returns orders and listings in the
common model (see models.py). The rest of the system only talks to this
interface, so adding a marketplace means adding one adapter file.
"""

import re
import unicodedata
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from ..models import Listing, Order, OrderItem, OrderStatus
from ..money import parse_money

# Any column whose normalized name contains one of these words is dropped
# before parsing. This is a safety net on top of each adapter's own list.
PERSONAL_DATA_KEYWORDS = (
    "comprador", "cliente", "destinatario", "cpf", "cnpj", "rg",
    "endereco", "telefone", "celular", "cep", "email",
)


class AdapterError(ValueError):
    """The file does not match what the adapter expects."""


@dataclass(frozen=True)
class ParsedFile:
    orders: tuple[Order, ...]
    listings: tuple[Listing, ...]


def _words(column: object) -> set[str]:
    """'Endereço de entrega' -> {'endereco', 'de', 'entrega'}."""
    text = unicodedata.normalize("NFKD", str(column)).encode("ascii", "ignore").decode().lower()
    return set(re.split(r"[^a-z0-9]+", text)) - {""}


def drop_personal_data(df: pd.DataFrame, extra_columns: frozenset[str] = frozenset()) -> pd.DataFrame:
    """Remove buyer name, CPF, address, phone and similar columns."""
    to_drop = [
        column for column in df.columns
        if column in extra_columns or _words(column) & set(PERSONAL_DATA_KEYWORDS)
    ]
    return df.drop(columns=to_drop)


class MarketplaceAdapter(ABC):
    """What every marketplace must provide."""

    name: str  # short id used on the command line, e.g. "shopee"
    label: str  # name shown to the user, e.g. "Shopee"

    def load(self, path: str | Path) -> ParsedFile:
        df = self.read(Path(path))
        df = drop_personal_data(df, self.personal_data_columns())
        return self.parse(df)

    def personal_data_columns(self) -> frozenset[str]:
        return frozenset()

    @abstractmethod
    def read(self, path: Path) -> pd.DataFrame:
        """Read the file with every cell as text."""

    @abstractmethod
    def parse(self, df: pd.DataFrame) -> ParsedFile:
        """Convert the rows into the common model."""


class TabularAdapter(MarketplaceAdapter):
    """Adapter for exports with one row per order line.

    Subclasses only declare the column names, status words and formats.
    A marketplace with a very different file can subclass
    MarketplaceAdapter directly instead.
    """

    # Common field -> column name in the marketplace file.
    columns: dict[str, str]
    # Status text in the file -> common status.
    statuses: dict[str, OrderStatus]
    date_format: str
    csv_separator: str = ","
    personal_columns: frozenset[str] = frozenset()

    REQUIRED_FIELDS = (
        "order_id", "status", "date", "listing_id", "title", "sku",
        "quantity", "unit_price", "commission", "seller_shipping",
    )

    def personal_data_columns(self) -> frozenset[str]:
        return self.personal_columns

    def read(self, path: Path) -> pd.DataFrame:
        if path.suffix.lower() in (".xlsx", ".xls"):
            return pd.read_excel(path, dtype=str, keep_default_na=False)
        return pd.read_csv(
            path, dtype=str, keep_default_na=False,
            sep=self.csv_separator, encoding="utf-8-sig",
        )

    def parse(self, df: pd.DataFrame) -> ParsedFile:
        missing = [self.columns[f] for f in self.REQUIRED_FIELDS if self.columns[f] not in df.columns]
        if missing:
            raise AdapterError(f"{self.label}: colunas ausentes: {', '.join(missing)}")

        headers: dict[str, tuple[date, OrderStatus]] = {}
        items: dict[str, list[OrderItem]] = {}
        listings: dict[str, Listing] = {}

        for index, row in df.iterrows():
            line = index + 2  # +1 for header, +1 because spreadsheets start at 1
            value = lambda field: str(row[self.columns[field]]).strip()  # noqa: E731
            try:
                order_id = value("order_id")
                if order_id not in headers:
                    headers[order_id] = (self._parse_date(value("date")), self._parse_status(value("status")))
                listing_id = value("listing_id")
                items.setdefault(order_id, []).append(OrderItem(
                    listing_external_id=listing_id,
                    quantity=int(value("quantity")),
                    unit_price=parse_money(value("unit_price")),
                    commission=parse_money(value("commission")),
                    seller_shipping=parse_money(value("seller_shipping")),
                ))
                listings.setdefault(listing_id, Listing(
                    marketplace=self.name,
                    external_id=listing_id,
                    title=value("title"),
                    seller_sku=value("sku") or None,
                ))
            except (ValueError, KeyError) as error:
                raise AdapterError(f"{self.label}, linha {line}: {error}") from error

        orders = tuple(
            Order(self.name, order_id, order_date, status, tuple(items[order_id]))
            for order_id, (order_date, status) in headers.items()
        )
        return ParsedFile(orders, tuple(listings.values()))

    def _parse_date(self, text: str) -> date:
        return datetime.strptime(text, self.date_format).date()

    def _parse_status(self, text: str) -> OrderStatus:
        try:
            return self.statuses[text]
        except KeyError:
            raise ValueError(f"status desconhecido: {text!r}") from None
