"""Imports marketplace files into the database without duplicating orders.

An order is identified by (marketplace, external id), which is also a
unique key in the table, so the database itself refuses duplicates.
- same order, same content: ignored ("unchanged");
- same order, new content (e.g. delivered -> returned): replaced ("updated").
"""

import hashlib
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..adapters import MarketplaceAdapter
from ..importer import ImportStats
from ..models import Listing, Order, OrderItem, Product
from .catalog import auto_link, cost_on, fill_pending_costs
from .tables import ImportRow, ListingRow, OrderItemRow, OrderRow, ProductRow


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def import_orders(
    session: Session, adapter: MarketplaceAdapter, path: str | Path, file_name: str | None = None
) -> ImportStats:
    """file_name: name to record in the import history (default: the path's name)."""
    path = Path(path)
    parsed = adapter.load(path)

    listings = _upsert_listings(session, adapter.name, parsed.listings)
    auto_link(session)

    ids = [o.external_id for o in parsed.orders]
    existing = {
        row.external_id: row
        for row in session.scalars(
            select(OrderRow).where(OrderRow.marketplace == adapter.name, OrderRow.external_id.in_(ids))
        )
    }

    batch = ImportRow(marketplace=adapter.name, file_name=file_name or path.name, file_sha256=_sha256(path))
    session.add(batch)
    stats = ImportStats()
    for order in parsed.orders:
        row = existing.get(order.external_id)
        if row is None:
            row = OrderRow(marketplace=order.marketplace, external_id=order.external_id)
            session.add(row)
            stats.new += 1
        elif to_order(row, with_costs=False) == order:
            stats.unchanged += 1
            continue
        else:
            stats.updated += 1
        row.order_date = order.order_date
        row.status = order.status
        row.last_import = batch
        row.items = [_item_row(position, item, listings) for position, item in enumerate(order.items)]

    batch.new_orders, batch.updated_orders, batch.unchanged_orders = stats.new, stats.updated, stats.unchanged
    session.flush()
    fill_pending_costs(session)
    return stats


def _upsert_listings(session: Session, marketplace: str, parsed: tuple[Listing, ...]) -> dict[str, ListingRow]:
    ids = [l.external_id for l in parsed]
    rows = {
        row.external_id: row
        for row in session.scalars(
            select(ListingRow).where(ListingRow.marketplace == marketplace, ListingRow.external_id.in_(ids))
        )
    }
    for listing in parsed:
        row = rows.get(listing.external_id)
        if row is None:
            row = ListingRow(marketplace=marketplace, external_id=listing.external_id)
            session.add(row)
            rows[listing.external_id] = row
        row.title = listing.title
        row.seller_sku = listing.seller_sku
    session.flush()
    return rows


def _item_row(position: int, item: OrderItem, listings: dict[str, ListingRow]) -> OrderItemRow:
    return OrderItemRow(
        position=position,
        listing=listings[item.listing_external_id],
        quantity=item.quantity,
        revenue=item.revenue,
        fees=item.fees,
        seller_shipping=item.seller_shipping,
        adjustments=item.adjustments,
        status=item.status,
        unit_cost_at_sale=None,  # filled from the cost history after flush
    )


# ---------------------------------------------------------------------------
# Database rows -> common model (used by the report)
# ---------------------------------------------------------------------------

def to_order(row: OrderRow, with_costs: bool = True) -> Order:
    return Order(
        marketplace=row.marketplace,
        external_id=row.external_id,
        order_date=row.order_date,
        status=row.status,
        items=tuple(
            OrderItem(
                listing_external_id=item.listing.external_id,
                quantity=item.quantity,
                revenue=item.revenue,
                fees=item.fees,
                seller_shipping=item.seller_shipping,
                adjustments=item.adjustments,
                status=item.status,
                unit_cost_at_sale=item.unit_cost_at_sale if with_costs else None,
            )
            for item in row.items
        ),
    )


def load_orders(session: Session) -> list[Order]:
    return [to_order(row) for row in session.scalars(select(OrderRow).order_by(OrderRow.order_date, OrderRow.id))]


def load_listings(session: Session) -> dict[tuple[str, str], Listing]:
    return {
        (row.marketplace, row.external_id): Listing(
            row.marketplace, row.external_id, row.title, row.seller_sku,
            row.product.sku if row.product else None,
        )
        for row in session.scalars(select(ListingRow))
    }


def load_products(session: Session) -> dict[str, Product]:
    return {
        row.sku: Product(row.sku, row.name, cost_on(row, date.today()))
        for row in session.scalars(select(ProductRow))
    }
