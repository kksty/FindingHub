"""Persistence boundary for the project transaction. No aggregate JSON copies on disk."""

from copy import deepcopy
from sqlalchemy import (
    Table,
    Column,
    String,
    Integer,
    JSON,
    MetaData,
    ForeignKey,
    Index,
    select,
    func,
    delete,
    insert,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB
from .db import Project, User

schema = MetaData()
Project.__table__.to_metadata(schema)
accounts = Table(
    "accounts",
    schema,
    Column("user_id", String, primary_key=True),
    Column("password_hash", String, nullable=False),
)
preferences = Table(
    "default_projects",
    schema,
    Column("username", String, primary_key=True),
    Column("project_id", String, nullable=False),
)
imports = Table(
    "import_jobs",
    schema,
    Column("id", String, primary_key=True),
    Column("project_id", String, index=True),
    Column("username", String),
    Column("updated", String),
    Column("data", JSON),
)
documents = Table(
    "finding_search",
    schema,
    Column("project_id", String, primary_key=True),
    Column("key", String, primary_key=True),
    Column("body", String, nullable=False),
)


def document(value):
    return " ".join(value.get(k, "") for k in ("title", "content", "number")).casefold()


children = ("discoveries", "revisions", "relations", "retests")
collections = {
    "findings": "findings",
    "reports": "reports",
    "attachments": "files",
    "export_jobs": "exports",
}
tables = {}
for name in ["memberships", *collections, *children, "report_items"]:
    t = Table(
        name,
        schema,
        Column("project_id", String, ForeignKey("projects.id"), primary_key=True),
        Column("parent", String, primary_key=True),
        Column("key", String, primary_key=True),
        Column("position", Integer, nullable=False),
        Column("payload", JSON().with_variant(JSONB, "postgresql"), nullable=False),
    )
    tables[name] = t
    Index("ix_" + name + "_key", t.c.project_id, t.c.key)


def records(p):
    for user, role in p["members"].items():
        yield "memberships", "", user, 0, {"role": role}
    for table, attr in collections.items():
        for k, obj in p[attr].items():
            nested = (
                children
                if table == "findings"
                else ("items",)
                if table == "reports"
                else ()
            )
            yield (
                table,
                "",
                k,
                0,
                {field: v for field, v in obj.items() if field not in nested},
            )
            for group in nested:
                for pos, item in enumerate(obj[group]):
                    if group == "items":
                        key = item["finding_id"]
                    elif group == "relations":
                        key = item["target_id"]
                    else:
                        key = str(item.get("id", item.get("version", pos)))
                    yield (
                        "report_items" if group == "items" else group,
                        k,
                        key,
                        pos,
                        item,
                    )


def split(p):
    header = {k: v for k, v in p.items() if k not in (*collections.values(), "members")}
    rows = {(t, parent, key): (pos, value) for t, parent, key, pos, value in records(p)}
    return header, rows


def sync(db, p, old, indexed=True):
    header, current = split(p)
    added = {}
    for key in old.keys() - current.keys():
        table, parent, k = key
        if indexed and table == "findings":
            db.execute(
                delete(documents).where(
                    documents.c.project_id == p["id"], documents.c.key == k
                )
            )
        t = tables[table]
        db.execute(
            delete(t).where(
                t.c.project_id == p["id"], t.c.parent == parent, t.c.key == k
            )
        )
    docs = []
    for key, (pos, value) in current.items():
        table, parent, k = key
        if indexed and table == "findings" and old.get(key) != (pos, value):
            body = document(value)
            if key not in old:
                docs.append(dict(project_id=p["id"], key=k, body=body))
            elif body != document(old[key][1]):
                db.execute(
                    update(documents)
                    .where(documents.c.project_id == p["id"], documents.c.key == k)
                    .values(body=body)
                )
        if key not in old:
            added.setdefault(table, []).append(
                dict(
                    project_id=p["id"],
                    parent=parent,
                    key=k,
                    position=pos,
                    payload=value,
                )
            )
        elif old[key] != (pos, value):
            t = tables[table]
            db.execute(
                update(t)
                .where(t.c.project_id == p["id"], t.c.parent == parent, t.c.key == k)
                .values(position=pos, payload=value)
            )
    if docs:
        db.execute(insert(documents), docs)
    for name, rows in added.items():
        db.execute(insert(tables[name]), rows)
    return header


def load(
    db,
    header,
    summary=False,
    files_only=False,
    keyword="",
    term="",
    only_members=False,
    job_id=None,
    skip_jobs=False,
    report_list=False,
    report_id=None,
):
    p = {**header, "members": {}, **{k: {} for k in collections.values()}}
    matched = None
    if term:
        matched = select(documents.c.key).where(
            documents.c.project_id == header["id"],
            documents.c.body.contains(term.casefold(), autoescape=True),
        )
    original = {}
    for name, t in tables.items():
        if report_list or report_id is not None:
            if name not in ("memberships", "reports", "report_items"):
                continue
        if only_members and name != "memberships":
            continue
        if skip_jobs and name == "export_jobs":
            continue
        if job_id is not None and name not in ["memberships", "export_jobs"]:
            continue
        if files_only and name not in ["memberships", "attachments"]:
            continue
        if summary and name in ["revisions", "attachments", "export_jobs"]:
            continue
        payload = t.c.payload
        if summary and db.dialect.name == "postgresql":
            fields = {
                "findings": "id title number version assignee claimed_at created_at created_by tags archived merged_into deadline notified_at attachment_ids retest_pending missing",
                "reports": "id name owner purpose round version cancelled"
                if report_list
                else "purpose cancelled",
                "report_items": "finding_id status",
                "discoveries": "source_ref submitted_by discovered_by",
                "relations": "relation target_id time",
                "retests": "time",
            }
            if name in fields:
                keys = fields[name].split()
                if name == "findings" and keyword:
                    keys.append("content")
                pairs = [x for k in keys for x in (k, t.c.payload[k])]
                if report_list and name == "reports":
                    pairs.extend(["created_at", t.c.payload["history"][0]["time"]])
                payload = func.jsonb_build_object(*pairs).label("payload")
        q = (
            select(t.c.key, t.c.parent, t.c.position, payload)
            .where(t.c.project_id == header["id"])
            .order_by(t.c.position)
        )
        if report_id is not None:
            if name == "reports":
                q = q.where(t.c.key == report_id)
            if name == "report_items":
                findings = tables["findings"]
                q = (
                    q.where(t.c.parent == report_id)
                    .outerjoin(
                        findings,
                        (findings.c.project_id == t.c.project_id)
                        & (findings.c.key == t.c.key),
                    )
                    .add_columns(
                        findings.c.payload["version"]
                        .as_integer()
                        .label("current_version")
                    )
                )
        if matched is not None:
            if name == "findings":
                q = q.where(t.c.key.in_(matched))
            elif name in children or name == "report_items":
                if not p["findings"]:
                    continue
                col = t.c.key if name == "report_items" else t.c.parent
                if db.dialect.name == "postgresql":
                    from sqlalchemy import any_

                    q = q.where(col == any_(list(p["findings"])))
                else:
                    q = q.where(col.in_(matched))
        if name == "export_jobs" and job_id is not None:
            q = q.where(t.c.key == job_id)
        for r in db.execute(q):
            value = r.payload
            original[name, r.parent, r.key] = (r.position, value)
            if name == "memberships":
                p["members"][r.key] = "admin" if r.key == "admin" else "member"
            elif name in collections:
                p[collections[name]][r.key] = dict(value)
                if name == "findings":
                    p["findings"][r.key].update({k: [] for k in children})
                if name == "reports":
                    p["reports"][r.key]["items"] = []
            elif name == "report_items":
                if report_id is not None:
                    value = {**value, "current_version": r.current_version}
                p["reports"][r.parent]["items"].append(value)
            else:
                p["findings"][r.parent][name].append(value)
    p["members"]["admin"] = "admin"
    return p, original


def fetch(s, row, **kw):
    p, original = load(s.connection(), row.data, **kw)
    row.original = original
    return deepcopy(p) if not kw.get("summary") else p


def save(s, row, p):
    row.data = sync(s.connection(), p, row.original)


def mine(s, user):
    m = tables["memberships"]
    if s.get(User, user).admin:
        return [(x, dict(role="admin")) for x in s.scalars(select(Project.data))]
    return s.execute(
        select(Project.data, m.c.payload)
        .join_from(Project, m, Project.id == m.c.project_id)
        .where(m.c.key == user)
    )
