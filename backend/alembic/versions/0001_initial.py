"""Tabelas da SPEC nos schemas public (dados reais) e synthetic."""

from alembic import op

from app.models import Base

revision = "0001"
down_revision = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE SCHEMA IF NOT EXISTS synthetic")
    for schema in ("public", "synthetic"):
        conn = op.get_bind().execution_options(schema_translate_map={None: schema})
        Base.metadata.create_all(conn)


def downgrade():
    for schema in ("public", "synthetic"):
        conn = op.get_bind().execution_options(schema_translate_map={None: schema})
        Base.metadata.drop_all(conn)
