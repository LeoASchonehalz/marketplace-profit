from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...adapters import ADAPTERS
from ...db.orders import load_listings, load_orders, load_products
from ...report import build_report
from ..deps import get_session, tax_rate
from ..schemas import (
    ListingOut, MarketplaceSummary, MonthSummary, ProductMarketplaceSummary, ProductRef,
    ProductSummary, ReportFilters, ReportOut, SummaryOut,
)

router = APIRouter(prefix="/api/report", tags=["relatório"])


def _label(marketplace: str) -> str:
    adapter = ADAPTERS.get(marketplace)
    return adapter.label if adapter else marketplace


@router.get("", response_model=ReportOut, summary="Lucro por produto, portal e mês")
def get_report(
    start: date | None = Query(None, description="Data inicial (inclusive), AAAA-MM-DD"),
    end: date | None = Query(None, description="Data final (inclusive), AAAA-MM-DD"),
    marketplace: str | None = Query(None, description="Filtra um portal, ex.: shopee"),
    product: str | None = Query(None, description="Filtra um produto pelo SKU"),
    rate: Decimal = Depends(tax_rate),
    session: Session = Depends(get_session),
) -> ReportOut:
    listings = load_listings(session)
    report = build_report(
        load_orders(session), listings, load_products(session), rate,
        start=start, end=end, marketplace=marketplace, product_id=product,
    )

    def by_label(item):
        key = item[0] if not isinstance(item[0], tuple) else item[0][0]
        return (not key.linked, key.label)

    return ReportOut(
        filters=ReportFilters(
            start=start, end=end, marketplace=marketplace, product=product, tax_rate_percent=rate * 100
        ),
        total=SummaryOut.from_summary(report.total),
        by_product=[
            ProductSummary(product=ProductRef.from_key(k), summary=SummaryOut.from_summary(s))
            for k, s in sorted(report.by_product.items(), key=by_label)
        ],
        by_marketplace=[
            MarketplaceSummary(marketplace=m, label=_label(m), summary=SummaryOut.from_summary(s))
            for m, s in sorted(report.by_marketplace.items())
        ],
        by_product_marketplace=[
            ProductMarketplaceSummary(
                product=ProductRef.from_key(k), marketplace=m, label=_label(m),
                summary=SummaryOut.from_summary(s),
            )
            for (k, m), s in sorted(report.by_product_and_marketplace.items(), key=lambda i: (*by_label(i), i[0][1]))
        ],
        by_month=[MonthSummary(month=m, summary=SummaryOut.from_summary(s)) for m, s in report.by_month.items()],
        unlinked_listings=[
            ListingOut(
                marketplace=l.marketplace, external_id=l.external_id, title=l.title,
                seller_sku=l.seller_sku, product_sku=None, link_source=None,
            )
            for l in report.unlinked_listings
        ],
    )
