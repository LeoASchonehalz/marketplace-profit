"""Interface shared by every marketplace adapter.

Each adapter reads one export file and returns orders and listings in the
common model (see models.py). The rest of the system only talks to this
interface, so adding a marketplace means adding one adapter file.
"""

import re
import unicodedata
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal
from pathlib import Path

import pandas as pd

from ..models import Listing, Order
from ..money import CENT, ZERO, parse_money, round_cents

# Any column with one of these words in its name is dropped right after the
# file is read, before any adapter code sees it.
PERSONAL_DATA_KEYWORDS = (
    "comprador", "cliente", "destinatario", "usuario", "cpf", "cnpj", "rg",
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


def drop_personal_data(df: pd.DataFrame) -> pd.DataFrame:
    """Remove buyer name, CPF, address, phone and similar columns."""
    to_drop = [column for column in df.columns if _words(column) & set(PERSONAL_DATA_KEYWORDS)]
    return df.drop(columns=to_drop)


class MarketplaceAdapter(ABC):
    """What every marketplace must provide."""

    name: str  # short id used on the command line, e.g. "shopee"
    label: str  # name shown to the user, e.g. "Shopee"

    def load(self, path: str | Path) -> ParsedFile:
        df = self.read(Path(path))
        df = drop_personal_data(df)
        return self.parse(df)

    @abstractmethod
    def read(self, path: Path) -> pd.DataFrame:
        """Read the file with every cell as text."""

    @abstractmethod
    def parse(self, df: pd.DataFrame) -> ParsedFile:
        """Convert the rows into the common model."""


# ---------------------------------------------------------------------------
# Helpers shared by adapters
# ---------------------------------------------------------------------------

def read_table(path: Path, anchor: str, sheet: str | int = 0, csv_separator: str = ",") -> pd.DataFrame:
    """Read a CSV or Excel file whose header row contains the column `anchor`.

    Some exports have title lines above the header, and their number is not
    fixed, so the header is found by content, never by position. Every cell
    is read as text: numbers are converted to Decimal later.
    """
    if path.suffix.lower() in (".xlsx", ".xls"):
        try:
            raw = pd.read_excel(path, sheet_name=sheet, header=None, dtype=str, keep_default_na=False)
        except ValueError as error:  # e.g. sheet "Vendas BR" not found
            raise AdapterError(f"{path.name}: não foi possível ler a planilha ({error})") from error
    else:
        raw = pd.read_csv(
            path, header=None, dtype=str, keep_default_na=False,
            sep=csv_separator, encoding="utf-8-sig",
        )
    for position, row in enumerate(raw.itertuples(index=False)):
        cells = [str(c).strip() for c in row]
        if anchor in cells:
            df = raw.iloc[position + 1:].reset_index(drop=True)
            df.columns = _unique(cells)
            df.attrs["header_line"] = position + 1  # 1-based line of the header
            return df[[c for c in df.columns if c]]  # drop unnamed columns
    raise AdapterError(f"cabeçalho com a coluna {anchor!r} não encontrado em {path.name}")


def _unique(names: list[str]) -> list[str]:
    """Rename repeated headers the way pandas does: Estado, Estado.1, ..."""
    seen: dict[str, int] = {}
    result = []
    for name in names:
        if name in seen:
            seen[name] += 1
            result.append(f"{name}.{seen[name]}")
        else:
            seen[name] = 0
            result.append(name)
    return result


def require_columns(df: pd.DataFrame, columns: list[str], label: str) -> None:
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise AdapterError(f"{label}: colunas ausentes: {', '.join(missing)}")


def money_or_zero(text: str) -> Decimal:
    return parse_money(text) if str(text).strip() else ZERO


def allocate(total: Decimal, weights: list[Decimal]) -> list[Decimal]:
    """Split `total` in cents, proportionally to `weights`.

    The parts always add up exactly to the total: rounding leftovers go to
    the parts that lost the most in rounding (largest remainder method).
    Used when a value exists only for the whole order, like the fees of a
    Mercado Livre pack or of a Shopee order with several items.
    """
    if not weights:
        return []
    weight_sum = sum(weights, ZERO)
    if weight_sum == 0:
        weights = [Decimal(1)] * len(weights)
        weight_sum = Decimal(len(weights))
    cents = round_cents(total) / CENT
    exact = [cents * w / weight_sum for w in weights]
    parts = [e.to_integral_value(rounding=ROUND_DOWN) for e in exact]
    leftover = int(cents - sum(parts))
    step = 1 if leftover >= 0 else -1
    order = sorted(range(len(parts)), key=lambda i: (exact[i] - parts[i]) * step, reverse=True)
    for i in order[:abs(leftover)]:
        parts[i] += step
    return [p * CENT for p in parts]
