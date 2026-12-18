from dataclasses import replace

from sales_profit.adapters import get_adapter
from sales_profit.importer import OrderBook
from sales_profit.models import OrderStatus


def test_importing_same_file_twice_does_not_duplicate(sample_dir):
    parsed = get_adapter("shopee").load(sample_dir / "shopee_pedidos.csv")
    book = OrderBook()
    first = book.add(parsed)
    second = book.add(parsed)
    assert first.new == 5
    assert (second.new, second.updated, second.unchanged) == (0, 0, 5)
    assert len(book.orders) == 5


def test_newer_status_replaces_older(sample_dir):
    parsed = get_adapter("shopee").load(sample_dir / "shopee_pedidos.csv")
    order = next(o for o in parsed.orders if o.external_id == "SP1001")
    returned = replace(parsed, orders=(replace(order, status=OrderStatus.RETURNED),))
    book = OrderBook()
    book.add(parsed)
    stats = book.add(returned)
    assert stats.updated == 1
    assert book.orders[("shopee", "SP1001")].status is OrderStatus.RETURNED


def test_same_id_in_different_marketplaces_are_different_orders(sample_dir):
    shopee = get_adapter("shopee").load(sample_dir / "shopee_pedidos.csv")
    order = shopee.orders[0]
    other = replace(shopee, orders=(replace(order, marketplace="mercadolivre"),))
    book = OrderBook()
    book.add(shopee)
    assert book.add(other).new == 1
