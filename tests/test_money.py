from decimal import Decimal

import pytest

from sales_profit.money import format_brl, parse_money, round_cents


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("10", "10"),
        ("10.50", "10.50"),
        ("10,50", "10.50"),
        ("R$ 1.234,56", "1234.56"),
        ("-3,10", "-3.10"),
        (" 7 ", "7"),
    ],
)
def test_parse_money(text, expected):
    assert parse_money(text) == Decimal(expected)


def test_parse_money_rejects_float():
    with pytest.raises(TypeError):
        parse_money(0.1)


@pytest.mark.parametrize("text", ["", "abc"])
def test_parse_money_rejects_invalid(text):
    with pytest.raises(ValueError):
        parse_money(text)


def test_round_cents_half_up():
    assert round_cents(Decimal("0.005")) == Decimal("0.01")


def test_format_brl():
    assert format_brl(Decimal("1234.5")) == "R$ 1.234,50"
    assert format_brl(Decimal("-2")) == "-R$ 2,00"
    assert format_brl(None) == "-"
