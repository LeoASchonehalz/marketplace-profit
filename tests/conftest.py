from pathlib import Path

import pytest

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "data" / "sample"
ML_FILE = SAMPLE_DIR / "ml_vendas_ficticio.xlsx"
SHOPEE_FILE = SAMPLE_DIR / "shopee_pedidos_ficticio.xlsx"
PRODUCTS_FILE = SAMPLE_DIR / "custos_ficticio.csv"
LINKS_FILE = SAMPLE_DIR / "links.csv"


@pytest.fixture
def sample_dir() -> Path:
    return SAMPLE_DIR


# ---------------------------------------------------------------------------
# Database fixtures (phase 2). Tests marked with `db` use the MySQL test
# database from TEST_DATABASE_URL and are skipped when it is not reachable.
# ---------------------------------------------------------------------------

import os  # noqa: E402

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.exc import OperationalError  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

PROJECT_DIR = Path(__file__).resolve().parent.parent
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "mysql+pymysql://app:app@localhost:3306/marketplace_profit_test?charset=utf8mb4",
)


def run_migrations(url: str) -> None:
    from alembic import command
    from alembic.config import Config

    config = Config(str(PROJECT_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_DIR / "migrations"))
    config.attributes["database_url"] = url
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")


@pytest.fixture(scope="session")
def db_engine():
    engine = create_engine(TEST_DATABASE_URL)
    try:
        with engine.connect():
            pass
    except OperationalError:
        pytest.skip("MySQL de teste indisponível: rode `docker compose up -d`")
    with engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for (table,) in conn.execute(text("SHOW TABLES")).all():
            conn.execute(text(f"DROP TABLE `{table}`"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
    run_migrations(TEST_DATABASE_URL)
    yield engine
    engine.dispose()


@pytest.fixture
def session(db_engine):
    """A session on empty tables."""
    from sales_profit.db.tables import Base

    with db_engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for table in Base.metadata.sorted_tables:
            conn.execute(text(f"DELETE FROM `{table.name}`"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
    with Session(db_engine, expire_on_commit=False) as session:
        yield session
