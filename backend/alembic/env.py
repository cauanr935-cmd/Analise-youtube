from alembic import context
from app.db import get_engine

with get_engine().connect() as connection:
    context.configure(connection=connection, version_table_schema="public")
    with context.begin_transaction():
        context.run_migrations()
