from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...adapters import ADAPTERS, get_adapter
from ...db.catalog import cost_on, fill_pending_costs, link_listing
from ...db.tables import ListingRow, ProductRow
from ..deps import get_session, not_found
from ..schemas import CostOut, LinkIn, ListingOut, MarketplaceOut, ProductOut

router = APIRouter(prefix="/api", tags=["cadastro"])


def _listing_out(row: ListingRow) -> ListingOut:
    return ListingOut(
        marketplace=row.marketplace, external_id=row.external_id, title=row.title,
        seller_sku=row.seller_sku, product_sku=row.product.sku if row.product else None,
        link_source=row.link_source,
    )


@router.get("/marketplaces", response_model=list[MarketplaceOut], summary="Portais disponíveis")
def list_marketplaces() -> list[MarketplaceOut]:
    return [MarketplaceOut(id=a.name, label=a.label) for a in ADAPTERS.values()]


@router.get("/products", response_model=list[ProductOut], summary="Produtos com custo atual e histórico")
def list_products(session: Session = Depends(get_session)) -> list[ProductOut]:
    today = date.today()
    result = []
    for row in session.scalars(select(ProductRow).order_by(ProductRow.name)):
        current = cost_on(row, today)
        result.append(ProductOut(
            sku=row.sku, name=row.name, current_cost=current, cost_pending=current is None,
            cost_history=[CostOut(valid_from=c.valid_from, unit_cost=c.unit_cost) for c in row.costs],
        ))
    return result


@router.get("/listings", response_model=list[ListingOut], summary="Anúncios e seus vínculos")
def list_listings(
    unlinked: bool = Query(False, description="Somente anúncios sem produto vinculado"),
    session: Session = Depends(get_session),
) -> list[ListingOut]:
    query = select(ListingRow).order_by(ListingRow.marketplace, ListingRow.external_id)
    if unlinked:
        query = query.where(ListingRow.product_id.is_(None))
    return [_listing_out(row) for row in session.scalars(query)]


@router.put(
    "/listings/{marketplace}/{external_id}/link", response_model=ListingOut,
    summary="Vincula um anúncio a um produto (vínculo manual)",
)
def put_link(marketplace: str, external_id: str, body: LinkIn, session: Session = Depends(get_session)) -> ListingOut:
    get_adapter(marketplace)  # 422 for an unknown marketplace
    exists = session.scalar(
        select(ListingRow).where(ListingRow.marketplace == marketplace, ListingRow.external_id == external_id)
    )
    if exists is None:
        raise not_found(f"anúncio {external_id!r} não encontrado em {marketplace}")
    link_listing(session, marketplace, external_id, body.sku)
    fill_pending_costs(session)
    return _listing_out(exists)
