from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import get_settings


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True)


@contextmanager
def session_scope(schema: str) -> Iterator[Session]:
    """Sessão presa a um schema. Faz commit ao sair sem erro."""
    engine = get_engine().execution_options(schema_translate_map={None: schema})
    with Session(engine, expire_on_commit=False) as session:
        session.info["schema"] = schema
        yield session
        session.commit()
