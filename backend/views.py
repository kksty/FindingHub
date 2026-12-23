from sqlalchemy import (
    MetaData,
    Table,
    Column,
    String,
    JSON,
    select,
    insert,
    delete,
    update,
    Integer,
)
from .catalog import catalog
from .service import check, Error
from .db import uid, now

saved = Table(
    "saved_views",
    MetaData(),
    Column("project_id", String, primary_key=True),
    Column("user_id", String, primary_key=True),
    Column("id", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("filters", JSON, nullable=False),
    Column("version", Integer, nullable=False),
    Column("updated_at", String, nullable=False),
)


def manage(s, op, user, args):
    pid = args["project_id"]
    owner = (saved.c.project_id == pid) & (saved.c.user_id == user)
    rows = (
        s.execute(select(saved).where(owner).order_by(saved.c.updated_at.desc()))
        .mappings()
        .all()
    )
    if op == "list_views":
        return dict(items=[dict(r) for r in rows])
    view_id = args.get("view_id")
    previous = next((r for r in rows if r.id == view_id), None)
    check((view_id is None) == ("expected_version" not in args))
    if view_id is not None:
        if not previous:
            raise Error()
        check(
            previous.version == args.get("expected_version"),
            "version_conflict",
            409,
            version=previous.version,
        )
    if op == "delete_view":
        s.execute(delete(saved).where(owner, saved.c.id == view_id))
        return dict(id=view_id, deleted=True)
    name = args["name"].strip()
    check(0 < len(name) <= 64 and len(str(args["filters"])) < 8192)
    check(not any(r.name == name and r.id != view_id for r in rows), "view_exists", 409)
    model = catalog["search_findings"]
    check(not {"project_id", "cursor", "limit"}.intersection(args["filters"]))
    filters = model(project_id=pid, **args["filters"]).model_dump(
        mode="json", exclude_none=True, exclude={"project_id"}
    )
    check(
        not (filters.get("period") and {"start", "end"}.intersection(filters)),
        "conflicting_range",
    )
    revision = previous.version + 1 if previous else 1
    values = dict(name=name, filters=filters, version=revision, updated_at=now())
    if previous:
        s.execute(update(saved).where(owner, saved.c.id == view_id).values(**values))
    else:
        check(len(rows) < 50, "quota", 413)
        view_id = uid()
        s.execute(
            insert(saved).values(project_id=pid, user_id=user, id=view_id, **values)
        )
    return dict(id=view_id, **values)
