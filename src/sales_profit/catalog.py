"""Product catalog and listing-to-product links.

products.csv: sku,nome,custo   (empty cost = "custo pendente")
links.csv:    marketplace,anuncio_id,sku   (manual links)

Linking rule: a manual link wins; otherwise a listing is linked
automatically when its seller SKU equals a product SKU.
"""

from dataclasses import replace
from pathlib import Path

import pandas as pd

from .models import Listing, Order, Product
from .money import parse_money

ListingKey = tuple[str, str]  # (marketplace, listing external id)


class CatalogError(ValueError):
    pass


def _read_csv(path: Path, required: list[str]) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise CatalogError(f"{path.name}: colunas ausentes: {', '.join(missing)}")
    return df


def load_products(path: str | Path) -> dict[str, Product]:
    path = Path(path)
    products: dict[str, Product] = {}
    for index, row in _read_csv(path, ["sku", "nome", "custo"]).iterrows():
        line = index + 2
        sku = row["sku"].strip()
        if not sku:
            raise CatalogError(f"{path.name}, linha {line}: sku vazio")
        if sku in products:
            raise CatalogError(f"{path.name}, linha {line}: sku repetido {sku!r}")
        cost_text = row["custo"].strip()
        try:
            cost = parse_money(cost_text) if cost_text else None
        except ValueError as error:
            raise CatalogError(f"{path.name}, linha {line}: {error}") from error
        if cost is not None and cost < 0:
            raise CatalogError(f"{path.name}, linha {line}: custo negativo")
        products[sku] = Product(sku, row["nome"].strip(), cost)
    return products


def load_links(path: str | Path | None) -> dict[ListingKey, str]:
    if path is None:
        return {}
    path = Path(path)
    return {
        (row["marketplace"].strip(), row["anuncio_id"].strip()): row["sku"].strip()
        for _, row in _read_csv(path, ["marketplace", "anuncio_id", "sku"]).iterrows()
    }


def link_listings(
    listings: list[Listing], products: dict[str, Product], manual_links: dict[ListingKey, str]
) -> list[Listing]:
    """Return the listings with product_sku filled when a link exists."""
    unknown = sorted({sku for sku in manual_links.values() if sku not in products})
    if unknown:
        raise CatalogError(f"links.csv aponta para sku inexistente: {', '.join(unknown)}")

    linked = []
    for listing in listings:
        sku = manual_links.get((listing.marketplace, listing.external_id))
        if sku is None and listing.seller_sku in products:
            sku = listing.seller_sku
        linked.append(Listing(
            listing.marketplace, listing.external_id, listing.title, listing.seller_sku, sku,
        ))
    return linked


def apply_current_costs(
    orders: list[Order], listings: dict[ListingKey, Listing], products: dict[str, Product]
) -> list[Order]:
    """File mode (no database): use today's catalog cost as the cost at sale date."""
    result = []
    for order in orders:
        items = []
        for item in order.items:
            sku = listings[(order.marketplace, item.listing_external_id)].product_sku
            items.append(replace(item, unit_cost_at_sale=products[sku].cost if sku else None))
        result.append(replace(order, items=tuple(items)))
    return result
