"""Database connection settings.

The URL comes from the DATABASE_URL environment variable. The default
matches docker-compose.yml, so `docker compose up -d` is enough locally.
"""

import os

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

DEFAULT_URL = "mysql+pymysql://app:app@localhost:3306/marketplace_profit?charset=utf8mb4"


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_URL)


def make_engine(url: str | None = None) -> Engine:
    # pool_pre_ping avoids errors when MySQL closed an idle connection.
    return create_engine(url or database_url(), pool_pre_ping=True)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
