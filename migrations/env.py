from alembic import context
from backend.db import engine, Base

with engine.begin() as c:
    context.configure(connection=c, target_metadata=Base.metadata)
    context.run_migrations()
