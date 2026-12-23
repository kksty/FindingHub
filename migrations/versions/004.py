"""Import checkpoints, account preferences and literal substring search."""

from alembic import op
from sqlalchemy import select, insert
from backend.repository import documents, imports, preferences, document, tables

revision = "004"
down_revision = "003"


def upgrade():
    db = op.get_bind()
    for table in (documents, imports, preferences):
        table.create(db)
    f = tables["findings"].c
    for rows in db.execute(
        select(f.project_id, f.key, f.payload).execution_options(yield_per=200)
    ).partitions(200):
        db.execute(
            insert(documents),
            [
                dict(project_id=r.project_id, key=r.key, body=document(r.payload))
                for r in rows
            ],
        )
    if db.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        op.execute(
            "CREATE INDEX ix_finding_search_body ON finding_search USING gin(body gin_trgm_ops)"
        )


def downgrade():
    for table in (documents, imports, preferences):
        table.drop(op.get_bind())
