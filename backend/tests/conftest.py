import os

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from alembic import command

# Banco próprio de testes; nada do .env real é usado.
TEST_URL = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://yt:yt@localhost:5434/yt_test")
os.environ.update(
    DATABASE_URL=TEST_URL, YOUTUBE_API_KEY="", DERIVED_METRICS_ENABLED="false",
    APP_PASSWORD="senha-de-teste", SECRET_KEY="x" * 40, ALERT_WEBHOOK_URL="",
)

from app import config  # noqa: E402
from app.db import get_engine, session_scope  # noqa: E402
from app.models import Base  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def database(tmp_path_factory):
    assert make_url(TEST_URL).database.endswith("_test"), "os testes apagam o banco: use um *_test"
    os.environ["MODELS_DIR"] = str(tmp_path_factory.mktemp("models"))
    os.environ["DATA_DIR"] = str(tmp_path_factory.mktemp("data"))
    config.get_settings.cache_clear()
    engine = create_engine(TEST_URL)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS synthetic CASCADE"))
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    command.upgrade(Config(config.BACKEND_DIR / "alembic.ini"), "head")
    yield
    get_engine().dispose()


def wipe(schema: str) -> None:
    with session_scope(schema) as db:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())


@pytest.fixture
def clean_real():
    wipe("public")
    yield
    wipe("public")
