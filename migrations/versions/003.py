"""Private, per-project search views."""

from alembic import op
from backend.views import saved

revision = "003"
down_revision = "002"


def upgrade():
    saved.create(op.get_bind())


def downgrade():
    saved.drop(op.get_bind())
