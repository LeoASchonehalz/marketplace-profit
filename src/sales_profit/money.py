"""Helpers for money values.

All money is handled as Decimal. Floats cannot represent values like 0.1
exactly, so sums of many prices drift by fractions of a cent.
"""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
ZERO = Decimal("0")


def parse_money(value: object) -> Decimal:
    """Convert a spreadsheet cell to Decimal.

    Accepts Brazilian format ("R$ 1.234,56") and plain format ("1234.56").
    Rule: if the text has a comma, the comma is the decimal separator and
    dots are thousands separators. Floats are rejected on purpose: the
    adapters must read every column as text.
    """
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        raise TypeError("money must be read as text, never as float")
    if isinstance(value, int):
        return Decimal(value)
    text = str(value).strip().replace("R$", "").replace(" ", "")
    if text == "":
        raise ValueError("empty money value")
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        return Decimal(text)
    except InvalidOperation as error:
        raise ValueError(f"invalid money value: {value!r}") from error


def round_cents(value: Decimal) -> Decimal:
    """Round to cents the way people expect (0.005 -> 0.01)."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def format_brl(value: Decimal | None) -> str:
    """Format as Brazilian currency: R$ 1.234,56."""
    if value is None:
        return "-"
    sign = "-" if value < 0 else ""
    text = f"{abs(round_cents(value)):,.2f}"  # 1,234.56
    text = text.replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{sign}R$ {text}"
