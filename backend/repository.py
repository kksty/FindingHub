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
    tuple_,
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


def contribution_count(db, pid):
    t = tables["discoveries"]
    return db.scalar(select(func.count()).select_from(t).where(t.c.project_id == pid))


def matching_documents(pid, term):
    return select(documents.c.key).where(
        documents.c.project_id == pid,
        documents.c.body.contains(term.casefold(), autoescape=True),
    )


def folder_counts(db, pid, include_archived=False):
    """Aggregate only paths, with one count per ancestor and no finding bodies."""
    t = tables["findings"].c
    path = func.coalesce(t.payload["folder"].as_string(), "")
    query = select(path, func.count()).where(t.project_id == pid)
    if not include_archived:
        query = query.where(
            t.payload["archived"].as_string().is_(None),
            t.payload["merged_into"].as_string().is_(None),
        )
    totals = {"": 0}
    for name, count in db.execute(query.group_by(path)):
        while True:
            totals[name] = totals.get(name, 0) + count
            if "/" not in name:
                break
            name = name.rsplit("/", 1)[0]
    return [
        {"folder": name, "count": totals[name]}
        for name in sorted(totals, key=lambda name: name.split("/"))
    ]


def page_offset(args, total, limit):
    last = max(0, (total - 1) // limit)
    return min(args.get("page_number", 1) - 1, last) * limit


def page_keys(db, pid, args):
    """Page by the same (created_at, id) ordering as service.search."""
    t = tables["findings"].c
    created = t.payload["created_at"].as_string()
    q = select(t.key).where(t.project_id == pid)
    for field in ("created_by", "assignee"):
        if field in args:
            q = q.where(t.payload[field].as_string() == args[field])
    if args.get("unclaimed"):
        q = q.where(t.payload["assignee"].as_string().is_(None))
    if not args.get("include_archived"):
        q = q.where(
            t.payload["archived"].as_string().is_(None),
            t.payload["merged_into"].as_string().is_(None),
        )
    if "folder" in args:
        path = func.coalesce(t.payload["folder"].as_string(), "")
        folder = args["folder"]
        condition = path == folder
        if folder:
            condition = condition | path.startswith(folder + "/", autoescape=True)
        q = q.where(condition)
    if term := args.get("keyword"):
        q = q.where(t.key.in_(matching_documents(pid, term)))
    total = db.scalar(q.with_only_columns(func.count()).select_from(tables["findings"]))
    asc = args.get("sort") == "asc"
    if "cursor" in args:
        cursor = args["cursor"]
        stamp = db.scalar(q.with_only_columns(created).where(t.key == cursor))
        if stamp is None:
            return None
        order = tuple_(created, t.key)
        q = q.where(order > (stamp, cursor) if asc else order < (stamp, cursor))
    q = q.order_by(created, t.key) if asc else q.order_by(created.desc(), t.key.desc())
    limit = args.get("limit", 20)
    if "page_number" in args:
        q = q.offset(page_offset(args, total, limit))
    keys = list(db.scalars(q.limit(limit + 1)))
    return keys[:limit], total, keys[limit - 1] if len(keys) > limit else None


def detail_filter(name, t, pid, fid, p):
    # Include both directions so the latest decision on each pair still wins.
    if name == "findings":
        r = tables["relations"].c
        return (
            (t.key == fid)
            | (t.payload["merged_into"].as_string() == fid)
            | t.key.in_(select(r.key).where(r.project_id == pid, r.parent == fid))
            | t.key.in_(select(r.parent).where(r.project_id == pid, r.key == fid))
        )
    if name == "relations":
        return (t.parent == fid) | (t.key == fid)
    if name == "discoveries":
        return t.parent.in_(
            [fid] + [k for k, f in p["findings"].items() if f["merged_into"] == fid]
        )
    if name in children:
        return t.parent == fid
    if name == "attachments":
        return t.key.in_(p["findings"].get(fid, {}).get("attachment_ids", []))
    if name == "reports":
        items = tables["report_items"].c
        return t.key.in_(
            select(items.parent).where(items.project_id == pid, items.key == fid)
        )
    if name == "report_items":
        return t.key == fid
    return True


def load(
    db,
    header,
    summary=False,
    files_only=False,
    keyword="",
    term="",
    queue_owner=None,
    only_members=False,
    job_id=None,
    skip_jobs=False,
    report_list=False,
    report_id=None,
    detail_id=None,
    edit_id=None,
    task_ids=None,
    attachment_ids=(),
    page_ids=None,
    skip=(),
    statistics=False,
    extended=False,
):
    p = {**header, "members": {}, **{k: {} for k in collections.values()}}
    matched = matching_documents(header["id"], term) if term else None
    original = {}
    for name, t in tables.items():
        if name in skip:
            continue
        if task_ids is not None and name in ("attachments", "export_jobs"):
            continue
        if edit_id is not None and name in ("reports", "report_items", "export_jobs"):
            continue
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
        if summary and (
            name in ["revisions", "export_jobs"]
            or (name == "attachments" and not extended)
        ):
            continue
        payload = t.c.payload
        if summary and db.dialect.name == "postgresql":
            fields = {
                "findings": "id title number version note note_version note_at note_by assignee claimed_at handoff created_at created_by tags folder asset_ips asset_hosts asset_companies archived merged_into deadline notified_at attachment_ids retest_pending missing",
                "reports": "id name owner purpose round version cancelled"
                if report_list
                else "purpose cancelled",
                "report_items": "finding_id status",
                "attachments": "path",
                "discoveries": "source_ref submitted_by discovered_by",
                "relations": "relation target_id time",
                "retests": "time",
            }
            if statistics:
                fields["findings"] = (
                    "id assignee claimed_at handoff created_at tags archived merged_into deadline notified_at retest_pending missing"
                )
            if name in fields:
                keys = fields[name].split()
                if name == "findings" and keyword and not extended:
                    keys.append("content")
                if extended and name == "findings":
                    keys.extend(["content", "metadata"])
                if extended and name == "discoveries":
                    keys.extend(["content", "attachment_ids"])
                pairs = [x for k in keys for x in (k, t.c.payload[k])]
                if report_list and name == "reports":
                    pairs.extend(["created_at", t.c.payload["history"][0]["time"]])
                payload = func.jsonb_build_object(*pairs).label("payload")
        q = (
            select(t.c.key, t.c.parent, t.c.position, payload)
            .where(t.c.project_id == header["id"])
            .order_by(t.c.position)
        )
        if detail_id is not None:
            q = q.where(detail_filter(name, t.c, header["id"], detail_id, p))
        if task_ids is not None:
            if name == "findings":
                q = q.where(t.c.key.in_(task_ids))
            elif name in children:
                q = q.where(t.c.parent.in_(task_ids))
            elif name == "reports":
                items = tables["report_items"].c
                q = q.where(
                    t.c.key.in_(
                        select(items.parent).where(
                            items.project_id == header["id"], items.key.in_(task_ids)
                        )
                    )
                )
            elif name == "report_items":
                # Releasing a task can remove its plan entry. Retain every sibling
                # so the plan is cancelled only when it is genuinely empty.
                if not p["reports"]:
                    continue
                q = q.where(t.c.parent.in_(list(p["reports"])))
        if edit_id is not None:
            # Load complete child collections so sync preserves their positions.
            if name == "findings":
                q = q.where(t.c.key == edit_id)
            elif name in children:
                q = q.where(t.c.parent == edit_id)
            elif name == "attachments":
                ids = attachment_ids or p["findings"].get(edit_id, {}).get(
                    "attachment_ids", []
                )
                if not ids:
                    continue
                q = q.where(t.c.key.in_(ids))
        if page_ids is not None:
            if name in ("findings", "report_items"):
                q = q.where(t.c.key.in_(page_ids))
            if name == "reports":
                items = tables["report_items"].c
                q = q.where(
                    t.c.key.in_(
                        select(items.parent).where(
                            items.project_id == header["id"], items.key.in_(page_ids)
                        )
                    )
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
        if queue_owner is not None and name == "findings":
            q = q.where(t.c.payload["assignee"].as_string() == queue_owner)
        if matched is not None or queue_owner is not None:
            if name == "findings":
                if matched is not None:
                    q = q.where(t.c.key.in_(matched))
            elif name in children or name == "report_items":
                if not p["findings"]:
                    continue
                col = t.c.key if name == "report_items" else t.c.parent
                if db.dialect.name == "postgresql":
                    from sqlalchemy import any_

                    q = q.where(col == any_(list(p["findings"])))
                else:
                    q = q.where(col.in_(list(p["findings"])))
        if name == "export_jobs" and job_id is not None:
            q = q.where(t.c.key == job_id)
        for r in db.execute(q):
            value = r.payload
            if not summary and detail_id is None:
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
    return p if kw.get("summary") or kw.get("detail_id") is not None else deepcopy(p)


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
