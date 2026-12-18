"""Products, cost history and listing links stored in the database.

Cost history rule:
- the first cost registered for a product applies to all past sales;
- a later change applies from `changes_from` (default: today), so the
  profit of older sales does not change.
Each order item stores the cost valid on its sale date (unit_cost_at_sale).
Items without cost are filled in later, when the cost or link appears.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..catalog import CatalogError, load_links, load_products
from .tables import ListingRow, OrderItemRow, OrderRow, ProductCostRow, ProductRow

FIRST_COST_DATE = date(2000, 1, 1)  # "since always"


@dataclass
class ProductImportStats:
    new_products: int = 0
    cost_changes: int = 0
    pending_costs: int = 0
    linked_listings: int = 0
    filled_items: int = 0


def import_products(session: Session, path: str | Path, changes_from: date | None = None) -> ProductImportStats:
    changes_from = changes_from or date.today()
    stats = ProductImportStats()
    existing = {p.sku: p for p in session.scalars(select(ProductRow))}

    for product in load_products(path).values():
        row = existing.get(product.sku)
        if row is None:
            row = ProductRow(sku=product.sku, name=product.name)
            session.add(row)
            stats.new_products += 1
        else:
            row.name = product.name

        if product.cost is None:
            if not row.costs:
                stats.pending_costs += 1
            continue
        if not row.costs:
            row.costs.append(ProductCostRow(valid_from=FIRST_COST_DATE, unit_cost=product.cost))
            stats.cost_changes += 1
        elif row.costs[-1].unit_cost != product.cost:
            if row.costs[-1].valid_from >= changes_from:
                row.costs[-1].unit_cost = product.cost  # same day: fix the value
            else:
                row.costs.append(ProductCostRow(valid_from=changes_from, unit_cost=product.cost))
            stats.cost_changes += 1

    session.flush()
    stats.linked_listings = auto_link(session)
    stats.filled_items = fill_pending_costs(session)
    return stats


def cost_on(product: ProductRow, day: date) -> Decimal | None:
    """Cost valid on `day`, or None when there is no cost yet."""
    valid = [c for c in product.costs if c.valid_from <= day]
    return valid[-1].unit_cost if valid else None


def _get_or_create_listing(session: Session, marketplace: str, external_id: str) -> ListingRow:
    listing = session.scalar(
        select(ListingRow).where(ListingRow.marketplace == marketplace, ListingRow.external_id == external_id)
    )
    if listing is None:
        listing = ListingRow(marketplace=marketplace, external_id=external_id, title="")
        session.add(listing)
    return listing


def link_listing(session: Session, marketplace: str, external_id: str, sku: str) -> None:
    """Manual link: always wins over the automatic one."""
    product = session.scalar(select(ProductRow).where(ProductRow.sku == sku))
    if product is None:
        raise CatalogError(f"sku inexistente: {sku!r}")
    listing = _get_or_create_listing(session, marketplace, external_id)
    if listing.product_id != product.id:
        listing.product = product
        _clear_costs(session, listing)
    listing.link_source = "manual"
    session.flush()


def import_links(session: Session, path: str | Path) -> int:
    links = load_links(path)
    for (marketplace, external_id), sku in links.items():
        link_listing(session, marketplace, external_id, sku)
    fill_pending_costs(session)
    return len(links)


def auto_link(session: Session) -> int:
    """Link unlinked listings whose seller SKU equals a product SKU."""
    products = {p.sku: p for p in session.scalars(select(ProductRow))}
    count = 0
    for listing in session.scalars(select(ListingRow).where(ListingRow.product_id.is_(None))):
        product = products.get(listing.seller_sku or "")
        if product is not None:
            listing.product = product
            listing.link_source = "auto"
            count += 1
    session.flush()
    return count


def _clear_costs(session: Session, listing: ListingRow) -> None:
    """The listing now points to another product: its old costs are wrong."""
    if listing.id is None:
        return
    for item in session.scalars(select(OrderItemRow).where(OrderItemRow.listing_id == listing.id)):
        item.unit_cost_at_sale = None


def fill_pending_costs(session: Session) -> int:
    """Copy the cost of the sale date into items that have no cost yet."""
    rows = session.execute(
        select(OrderItemRow, OrderRow.order_date, ListingRow)
        .join(OrderRow, OrderItemRow.order_id == OrderRow.id)
        .join(ListingRow, OrderItemRow.listing_id == ListingRow.id)
        .where(OrderItemRow.unit_cost_at_sale.is_(None), ListingRow.product_id.is_not(None))
    ).all()
    filled = 0
    for item, order_date, listing in rows:
        cost = cost_on(listing.product, order_date)
        if cost is not None:
            item.unit_cost_at_sale = cost
            filled += 1
    session.flush()
    return filled
