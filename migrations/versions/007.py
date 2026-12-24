"""Recover the start of existing claims from their historical revisions."""

from alembic import op
from sqlalchemy import select, update
from backend.repository import tables

revision = "007"
down_revision = "006"


def upgrade():
    db = op.get_bind()
    f, r = tables["findings"], tables["revisions"]
    acquired = (
        select(r.c.payload["time"].as_string())
        .where(
            r.c.project_id == f.c.project_id,
            r.c.parent == f.c.key,
            r.c.payload["action"].as_string().in_(["claim_finding", "assign_finding"]),
            r.c.payload["assignee"].as_string() == f.c.payload["assignee"].as_string(),
        )
        .order_by(r.c.position.desc())
        .limit(1)
        .scalar_subquery()
    )
    rows = select(
        f.c.project_id, f.c.key, f.c.payload, acquired.label("acquired")
    ).where(
        f.c.payload["assignee"].as_string().is_not(None),
        f.c.payload["claimed_at"].as_string().is_(None),
    )
    for row in db.execute(rows):
        if row.acquired:
            db.execute(
                update(f)
                .where(f.c.project_id == row.project_id, f.c.key == row.key)
                .values(payload={**row.payload, "claimed_at": row.acquired})
            )


def downgrade():
    # Older versions ignore this optional field.
    pass
