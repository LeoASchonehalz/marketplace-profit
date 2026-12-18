"""Shared dependencies: database session and common query parameters."""

import os
from collections.abc import Iterator
from decimal import Decimal

from fastapi import HTTPException, Query, Request
from sqlalchemy.orm import Session

DEFAULT_TAX_PERCENT = Decimal(os.environ.get("TAX_RATE_PERCENT", "6"))


def get_session(request: Request) -> Iterator[Session]:
    """One transaction per request: commit on success, rollback on error."""
    with request.app.state.session_factory.begin() as session:
        yield session


def tax_rate(
    tax_rate: Decimal = Query(
        DEFAULT_TAX_PERCENT, ge=0, lt=100, description="Alíquota de imposto em % sobre o faturamento"
    ),
) -> Decimal:
    return tax_rate / 100


def not_found(message: str) -> HTTPException:
    return HTTPException(status_code=404, detail=message)
