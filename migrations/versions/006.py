"""Retire the separate report review step without implying delivery."""

from alembic import op
from sqlalchemy import select, update
from backend.repository import tables
from backend.views import saved

revision = "006"
down_revision = "005"


def upgrade():
    db = op.get_bind()
    # Leave the report's audit history and pinned evidence unchanged.
    for table, column, field in [
        (tables["report_items"], "payload", "status"),
        (saved, "filters", "report_status"),
    ]:
        payload = table.c[column]
        keys = list(table.primary_key.columns)
        query = select(*keys, payload).where(payload[field].as_string() == "reviewed")
        for row in db.execute(query).mappings():
            value = {**row[column], field: "drafted"}
            db.execute(
                update(table)
                .where(*(k == row[k.name] for k in keys))
                .values({column: value})
            )


def downgrade():
    # Drafted is also valid on 005. Never infer a past review from a draft.
    pass
