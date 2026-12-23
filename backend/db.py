import hashlib
import os
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import JSON, Boolean, String, create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.mutable import MutableDict
from sqlalchemy.orm import DeclarativeBase, Session
from sqlalchemy.orm import mapped_column as col

from sqlalchemy import URL
from pathlib import Path

database = os.getenv("DATABASE_URL", "sqlite:///hub.db")
if path := os.getenv("DB_PASSWORD_FILE"):
    database = URL.create(
        "postgresql+psycopg",
        username="postgres",
        password=Path(path).read_text().strip(),
        host="db",
        database="postgres",
    )
engine = create_engine(database, pool_pre_ping=True, hide_parameters=True)


def uid():
    return str(uuid.uuid4())


def now(days=0):
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


def digest(b):
    return hashlib.sha256(b).hexdigest()


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id = col(String, primary_key=True, default=uid)
    name = col(String, unique=True)
    admin = col(Boolean, default=False)
    disabled = col(Boolean, default=False)


class Token(Base):
    __tablename__ = "tokens"
    id = col(String, primary_key=True, default=uid)
    hash = col(String, unique=True)
    user = col(String, index=True)
    scope = col(String)
    expires = col(String)
    revoked = col(String)


class Project(Base):
    __tablename__ = "projects"
    id = col(String, primary_key=True)
    data = col(
        MutableDict.as_mutable(JSON().with_variant(JSONB, "postgresql")), nullable=False
    )


class Receipt(Base):
    __tablename__ = "receipts"
    id = col(String, primary_key=True)
    hash = col(String)
    result = col(JSON)


class Event(Base):
    __tablename__ = "events"
    id = col(String, primary_key=True)
    project = col(String, index=True)
    user = col(String)
    client = col(String)
    action = col(String)
    resource = col(String, index=True)
    time = col(String, index=True)
    result = col(String)


def issue(s, user, scope, days):
    raw = secrets.token_urlsafe(40)
    t = Token(user=user, hash=digest(raw.encode()), scope=scope, expires=now(days))
    s.add(t)
    s.flush()
    return dict(token=raw, id=t.id, expires=t.expires)


if __name__ == "__main__":
    with Session(engine) as s, s.begin():
        if s.scalar(select(User)):
            raise SystemExit("Already initialized")
        s.add(User(id="admin", name="admin", admin=True))
        print(issue(s, "admin", "web", 30)["token"])
