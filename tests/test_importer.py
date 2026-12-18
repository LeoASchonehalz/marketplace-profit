from dataclasses import replace

from conftest import ML_FILE, SHOPEE_FILE
from sales_profit.adapters import get_adapter
from sales_profit.importer import OrderBook
from sales_profit.models import OrderStatus


def test_importing_same_file_twice_does_not_duplicate():
    parsed = get_adapter("shopee").load(SHOPEE_FILE)
    book = OrderBook()
    first = book.add(parsed)
    second = book.add(parsed)
    assert first.new == 6
    assert (second.new, second.updated, second.unchanged) == (0, 0, 6)
    assert len(book.orders) == 6


def test_newer_status_replaces_older():
    parsed = get_adapter("shopee").load(SHOPEE_FILE)
    order = parsed.orders[0]
    returned = replace(parsed, orders=(replace(order, status=OrderStatus.RETURNED),))
    book = OrderBook()
    book.add(parsed)
    assert book.add(returned).updated == 1
    assert book.orders[order.key].status is OrderStatus.RETURNED


def test_orders_from_different_marketplaces_do_not_collide():
    book = OrderBook()
    book.add(get_adapter("shopee").load(SHOPEE_FILE))
    stats = book.add(get_adapter("mercadolivre").load(ML_FILE))
    assert stats.new == 6
    assert len(book.orders) == 12
