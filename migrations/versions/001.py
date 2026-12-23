from backend.db import Base
from alembic import op

revision = "001"
down_revision = None


def upgrade():
    Base.metadata.create_all(op.get_bind())
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE INDEX project_search ON projects USING gin(data)")


def downgrade():
    Base.metadata.drop_all(op.get_bind())
