from datetime import date
from decimal import Decimal

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from sales_profit.db.tables import Base, ProductCostRow, ProductRow

pytestmark = pytest.mark.db


def test_migrations_match_tables(db_engine):
    with db_engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_money_comes_back_as_decimal(session):
    product = ProductRow(sku="X", name="Produto X")
    product.costs.append(ProductCostRow(valid_from=date(2026, 1, 1), unit_cost=Decimal("14.1234")))
    session.add(product)
    session.commit()
    session.expire_all()
    cost = session.query(ProductCostRow).one().unit_cost
    assert isinstance(cost, Decimal)
    assert cost == Decimal("14.1234")
