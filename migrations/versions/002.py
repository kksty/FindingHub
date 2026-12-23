"""Normalize project children, preserving IDs and ordered histories."""

from alembic import op
from sqlalchemy import select, update
from backend.repository import schema, tables, sync, load

revision = "002"
down_revision = "001"


def upgrade():
    db = op.get_bind()
    schema.create_all(db, tables=[*tables.values(), schema.tables["accounts"]])
    projects = schema.tables["projects"]
    for row in db.execute(select(projects)).all():
        header = sync(db, row.data, {}, indexed=False)
        db.execute(update(projects).where(projects.c.id == row.id).values(data=header))
    if db.dialect.name == "postgresql":
        for table, field in [
            ("findings", "created_at"),
            ("findings", "assignee"),
            ("discoveries", "source_ref"),
            ("discoveries", "submitted_by"),
            ("export_jobs", "status"),
        ]:
            op.execute(
                f"CREATE INDEX ix_{table}_{field} ON {table}(project_id,(payload->>'{field}'))"
            )
        op.execute(
            "CREATE INDEX ix_findings_tags ON findings USING gin ((payload->'tags'))"
        )
        op.execute(
            "CREATE UNIQUE INDEX ix_findings_number ON findings(project_id,(payload->>'number'))"
        )


def downgrade():
    db = op.get_bind()
    projects = schema.tables["projects"]
    for row in db.execute(select(projects)).all():
        data, _ = load(db, row.data)
        db.execute(update(projects).where(projects.c.id == row.id).values(data=data))
    schema.drop_all(db, tables=[*tables.values(), schema.tables["accounts"]])
