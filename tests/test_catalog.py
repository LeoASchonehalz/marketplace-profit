from decimal import Decimal

import pytest

from sales_profit.catalog import CatalogError, link_listings, load_links, load_products
from sales_profit.models import Listing, Product


def test_load_products_keeps_pending_cost(sample_dir):
    products = load_products(sample_dir / "custos_ficticio.csv")
    assert products["CAN-350"].cost == Decimal("14.00")
    assert products["LUM-USB"].cost is None


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("sku,nome,custo\nA,x,1\nA,y,2\n", "repetido"),
        ("sku,nome,custo\nA,x,-1\n", "negativo"),
        ("sku,nome\nA,x\n", "ausentes"),
        ("sku,nome,custo\nA,x,abc\n", "linha 2"),
    ],
)
def test_load_products_errors(tmp_path, content, message):
    path = tmp_path / "products.csv"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(CatalogError, match=message):
        load_products(path)


def test_load_links(sample_dir):
    assert load_links(sample_dir / "links.csv") == {("shopee", "FONEX-PRETO"): "FONE-X-PT"}
    assert load_links(None) == {}


PRODUCTS = {"A": Product("A", "Produto A", Decimal("1")), "B": Product("B", "Produto B", None)}


def test_link_by_same_sku_and_manual_link_wins():
    listings = [
        Listing("shopee", "1", "auto", seller_sku="A"),
        Listing("shopee", "2", "manual", seller_sku="A"),
        Listing("shopee", "3", "sem sku"),
        Listing("shopee", "4", "sku desconhecido", seller_sku="Z"),
    ]
    linked = link_listings(listings, PRODUCTS, {("shopee", "2"): "B"})
    assert [l.product_sku for l in linked] == ["A", "B", None, None]


def test_manual_link_to_unknown_sku_fails():
    with pytest.raises(CatalogError, match="Z"):
        link_listings([], PRODUCTS, {("shopee", "1"): "Z"})
