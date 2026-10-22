"""Salon application connections; identity credentials are never used here."""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.settings import load_settings


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        load_settings().database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3, "options": "-c timezone=UTC"},
    )


def get_db() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
