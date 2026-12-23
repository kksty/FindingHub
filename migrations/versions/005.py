"""Backup policy and durable scheduler state."""

from alembic import op

revision = "005"
down_revision = "004"


def upgrade():
    op.execute("""CREATE TABLE backup_policy (
    id integer primary key, days integer not null default 1, keep_count integer not null default 3,
    folder varchar(64) not null default 'daily', enabled boolean not null default true,
    requested boolean not null default false, state varchar(20) not null default 'idle',
    last_success bigint not null default 0, filename varchar(200), heartbeat bigint not null default 0,
    retry_after bigint not null default 0)""")
    op.execute("INSERT INTO backup_policy(id) VALUES(1)")


def downgrade():
    op.execute("DROP TABLE backup_policy")
