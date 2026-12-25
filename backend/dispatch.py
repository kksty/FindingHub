from .db import digest
from .searching import EXTENDED
from .imports import manage_import, evidence
from .repository import preferences, page_keys, contribution_count, folder_counts
from sqlalchemy import delete, insert
from backend.db import Event, Receipt, engine, Session, User
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from .repository import fetch, save, mine, sync, split
import json
from datetime import UTC

from sqlalchemy.exc import IntegrityError

from .catalog import catalog
from .service import (
    Error,
    Project,
    auth,
    check,
    check_search_range,
    finding,
    find_duplicates,
    maximum,
    now,
    pack,
    project,
    require,
    search,
    select,
    uid,
    version,
)
from .workflow import report, transfer
from .views import manage


def search_all(s, user, args, lead):
    """Use the same project authorization, filters and local calendar as single-project search."""
    limit = args.get("limit", 20)
    check(1 <= limit <= 100)
    params = {k: v for k, v in args.items() if k not in ("limit", "cursor")}
    cursor = args.get("cursor")
    check(cursor != "", "invalid_cursor")
    items = []
    total = 0
    more = False
    for header, _ in sorted(mine(s, user), key=lambda pair: pair[0]["id"]):
        pid = header["id"]
        row = project(s, pid, user, False)
        extended = any(params.get(k) for k in EXTENDED)
        p = fetch(
            s, row, summary=True, extended=extended, keyword=bool(params.get("keyword"))
        )
        current = cursor and cursor.startswith(pid + "/")
        remaining = limit - len(items)
        options = {**params, "limit": max(1, remaining)}
        if current:
            options["cursor"] = cursor[len(pid) + 1 :]
        result = search(p, options, user, lead=lead)
        total += result["total"]
        if cursor and not current:
            continue
        cursor = None
        if not remaining:
            more = more or bool(result["total"])
            continue
        items.extend(
            dict(
                f,
                project_id=pid,
                project_name=p["name"],
                project_archived=p["archived"],
                timezone=p["timezone"],
            )
            for f in result["items"]
        )
        more = bool(result["next_cursor"])
    check(cursor is None, "invalid_cursor")
    return dict(
        items=items,
        total=total,
        next_cursor=items[-1]["project_id"] + "/" + items[-1]["id"]
        if more and items
        else None,
    )


def execute(n, args, key, client):
    try:
        return _execute(n, args, key, client)
    except Error as exc:
        with Session(engine) as s, s.begin():
            try:
                u, _ = auth(s, key)
            except Error:
                raise exc
            pid = args.get("project_id", "")
            if not isinstance(pid, str):
                pid = ""
            try:
                project(s, pid, u.id, False)
            except Error:
                pid = ""
            s.add(
                Event(
                    id=exc.body["request_id"],
                    user=u.id,
                    client=client,
                    action=n if n in catalog else "unknown",
                    project=pid,
                    resource=str(args.get("finding_id", ""))[:36] if pid else "",
                    time=now(),
                    result=exc.body["code"],
                )
            )
        raise


def _execute(n, args, key, client):
    rid = uid()
    try:
        model = catalog[n](**args)
        if n in ("search_findings", "search_all_findings"):
            check_search_range(model)
        a = model.model_dump(mode="json", exclude_none=True)
        for k, v in model:
            if k in ("start", "end", "notified_at", "deadline") and v:
                a[k] = v.astimezone(UTC).isoformat()
        write = "idempotency_key" in a
        with Session(engine) as s, s.begin():
            u, t = auth(s, key)
            user = u.id
            pid = a.get("project_id", "")
            if n == "create_project" and not a["name"].strip():
                raise Error("invalid", 400)
            private_view = n in ("list_views", "save_view", "delete_view")
            if pid:
                row = project(s, pid, user, write or n == "get_export")
                page = None
                skip = {"discoveries"} if n == "get_statistics" else set()
                term = ""
                personal_queue = False
                task_ids = None
                if n in (
                    "set_finding_note",
                    "claim_finding",
                    "assign_finding",
                    "release_finding",
                ):
                    task_ids = [a["finding_id"]]
                elif n in ("batch_manage_findings", "batch_set_finding_notes"):
                    check(0 < len(a["items"]) <= 100)
                    task_ids = [
                        item["finding_id"]
                        for item in a["items"]
                        if isinstance(item.get("finding_id"), str)
                    ]
                extended = n == "find_duplicates" or (
                    n == "search_findings" and any(a.get(k) for k in EXTENDED)
                )
                if n == "search_findings" and "page_number" in a:
                    check(a["page_number"] >= 1 and "cursor" not in a)
                if n == "search_findings" and not extended:
                    discoveries = any(
                        k in a for k in ("mine", "discovered_by", "source_ref")
                    )
                    if not discoveries:
                        skip.add("discoveries")
                    if a.get("queue") != "duplicate":
                        skip.add("relations")
                    if a.get("queue") != "retest":
                        skip.add("retests")
                    if set(a) <= {
                        "project_id",
                        "keyword",
                        "folder",
                        "created_by",
                        "assignee",
                        "unclaimed",
                        "sort",
                        "limit",
                        "cursor",
                        "page_number",
                        "include_archived",
                    }:
                        check(1 <= a.get("limit", 20) <= 100)
                        page = page_keys(s.connection(), pid, a)
                        check(page is not None, "invalid_cursor")
                        a.pop("cursor", None)
                        a.pop("page_number", None)
                        a.pop("keyword", None)
                    elif not discoveries and a.get("queue") != "duplicate":
                        term = a.pop("keyword", "")
                        personal_queue = a.get("queue") in ("claimed", "incoming")
                p = fetch(
                    s,
                    row,
                    skip=skip,
                    statistics=n == "get_statistics",
                    page_ids=page[0] if page else None,
                    detail_id=a["finding_id"] if n == "get_finding" else None,
                    edit_id=a["finding_id"]
                    if n
                    in (
                        "update_finding",
                        "add_discovery",
                        "add_retest",
                        "archive_finding",
                        "restore_finding",
                        "restore_revision",
                    )
                    else None,
                    attachment_ids=a.get("attachment_ids"),
                    task_ids=task_ids,
                    extended=extended,
                    keyword=n == "find_duplicates" or bool(a.get("keyword")),
                    term=term,
                    queue_owner=user if personal_queue else None,
                    only_members=private_view
                    or n.endswith("_project")
                    or n
                    in (
                        "get_activity",
                        "list_folders",
                        "create_import",
                        "list_imports",
                        "get_import",
                    ),
                    files_only=n
                    in ("prepare_upload", "complete_upload", "prepare_download"),
                    job_id=a.get("export_id") if n == "get_export" else None,
                    skip_jobs=n != "get_export",
                    report_list=n == "list_reports",
                    report_id=a.get("report_id") if n == "get_report" else None,
                    summary=n
                    in (
                        "list_reports",
                        "search_findings",
                        "find_duplicates",
                        "get_statistics",
                        "get_activity",
                        "get_project",
                    ),
                )
                lead = u.admin
                if lead and user not in p["members"]:
                    p["members"][user] = "admin"
                if write and not private_view:
                    require(
                        (
                            not p["archived"]
                            or n
                            in [
                                "restore_project",
                                "prepare_download",
                                "export_report",
                                "export_findings",
                            ]
                        )
                    )
            if write:
                h = digest(json.dumps([user, pid, n, a["idempotency_key"]]).encode())
                fingerprint = digest(json.dumps(a, sort_keys=True).encode())
                receipt = s.get(Receipt, h)
                if receipt:
                    check(receipt.hash == fingerprint, "idempotency_conflict", 409)
                    return receipt.result
            if n == "assign_finding" or (
                n == "batch_manage_findings" and a.get("action") == "assign"
            ):
                targets = [a] if n == "assign_finding" else a["items"]
                check(0 < len(targets) <= 100)
                for target in targets:
                    name = target.get("assignee")
                    check(isinstance(name, str) and name in p["members"])
                    account = s.get(User, name)
                    check(account and not account.disabled, "inactive_member", 409)
            if n == "search_all_findings":
                out = search_all(s, user, a, u.admin)
            elif n == "get_context":
                default = s.scalar(
                    select(preferences.c.project_id).where(
                        preferences.c.username == user
                    )
                )
                zone = (
                    s.scalar(
                        select(Project.data["timezone"].as_string()).where(
                            Project.id == default
                        )
                    )
                    if default
                    else None
                )
                out = dict(
                    user=user,
                    name=u.name,
                    admin=u.admin,
                    default_project_id=default,
                    max_bytes=maximum,
                    timezone=zone or "Asia/Shanghai",
                )
            elif n == "list_projects":
                out = dict(
                    items=[
                        dict(
                            **pack(
                                header, "id", "name", "archived", "version", "timezone"
                            ),
                            role="admin" if u.admin else "member",
                        )
                        for header, membership in mine(s, user)
                    ]
                )
            elif n == "create_project":
                pid = uid()
                zone = a.get("timezone", "Asia/Shanghai")
                ZoneInfo(zone)
                p = dict(
                    id=pid,
                    name=a["name"],
                    version=1,
                    members={user: "member", "admin": "admin"},
                    timezone=zone,
                    archived=None,
                    findings={},
                    reports={},
                    files={},
                    tickets={},
                    exports={},
                )
                s.add(Project(id=pid, data=split(p)[0]))
                s.flush()
                sync(s.connection(), p, {})
                out = pack(p, "id", "version", "name")
            elif not pid:
                raise Error()
            elif n == "set_default_project":
                s.execute(delete(preferences).where(preferences.c.username == user))
                s.execute(insert(preferences).values(username=user, project_id=pid))
                out = dict(id=pid, version=p["version"])
            elif n == "check_evidence":
                out = evidence(p, a)
            elif n.endswith("_import") or n == "list_imports":
                out = manage_import(s, p, n, a, user, client)
            elif n.endswith("_project"):
                if write and not private_view:
                    require(lead)
                    version(p, a)
                    if n == "update_project":
                        if "timezone" in a:
                            ZoneInfo(a["timezone"])
                        p.update(
                            {
                                k: a[k]
                                for k in ("name", "timezone", "convention")
                                if k in a
                            }
                        )
                    else:
                        p["archived"] = now() if n == "archive_project" else None
                    if n == "archive_project":
                        s.execute(
                            delete(preferences).where(preferences.c.project_id == pid)
                        )
                    p["version"] += 1
                out = pack(
                    p,
                    "id",
                    "name",
                    "version",
                    "members",
                    "archived",
                    "timezone",
                    "convention",
                )
                if n == "get_project":
                    out["active_members"] = list(
                        s.scalars(
                            select(User.id)
                            .where(User.id.in_(p["members"]), User.disabled.is_(False))
                            .order_by(User.id)
                        )
                    )
            elif private_view:
                out = manage(s, n, user, a)
            elif n == "list_folders":
                out = dict(
                    items=folder_counts(
                        s.connection(), pid, a.get("include_archived", False)
                    )
                )
            elif n == "find_duplicates":
                out = find_duplicates(p["findings"], a)
            elif n == "search_findings":
                out = search(p, a, user, lead=lead)
                if page:
                    out.update(total=page[1], next_cursor=page[2])
            elif n == "get_statistics":
                fs = list(p["findings"].values())
                from datetime import datetime, timedelta

                zone = ZoneInfo(p["timezone"])
                today = datetime.now(zone).date()
                trend = {str(today - timedelta(days=i)): 0 for i in reversed(range(7))}
                for f in fs:
                    day = str(
                        datetime.fromisoformat(f["created_at"]).astimezone(zone).date()
                    )
                    if day in trend:
                        trend[day] += 1
                out = dict(
                    trend=trend,
                    contributions=contribution_count(s.connection(), pid),
                    notified=sum(bool(f.get("notified_at")) for f in fs),
                )
                search(p, {}, user, counts=out, lead=lead)
            elif n == "get_activity":
                q = select(Event).where(Event.project == pid)
                for k, column in [
                    ("user", Event.user),
                    ("client", Event.client),
                    ("operation", Event.action),
                ]:
                    if a.get(k):
                        q = q.where(column == a[k])
                if a.get("finding_id"):
                    q = q.where(Event.resource == a["finding_id"])
                out = dict(
                    items=[
                        pack(
                            vars(e),
                            "id",
                            "action",
                            "time",
                            "user",
                            "client",
                            "resource",
                            "result",
                        )
                        for e in s.scalars(q.order_by(Event.time.desc()).limit(100))
                    ]
                )
            elif n in [
                "prepare_upload",
                "complete_upload",
                "prepare_download",
                "export_findings",
                "export_report",
                "get_export",
            ]:
                out = transfer(p, n, a, user)
            elif "report" in n:
                out = report(p, n, a, user, lead)
            else:
                out = finding(p, n, a, user, lead)
            out = dict(out, request_id=rid)
            if a.get("dry_run"):
                s.expunge(row)
                s.add(
                    Event(
                        id=rid,
                        user=user,
                        client=client,
                        action=n,
                        project=pid,
                        resource=a.get("finding_id", pid),
                        time=now(),
                        result="dry_run",
                    )
                )
                return out
            if (
                pid
                and not private_view
                and n != "create_project"
                and (write or n == "get_export")
            ):
                if (
                    u.admin
                    and user != "admin"
                    and ("memberships", "", user) not in row.original
                ):
                    p["members"].pop(user, None)
                save(s, row, p)
            if write:
                s.add(Receipt(id=h, hash=fingerprint, result=out))
            if n == "record_written_report":
                for fid in a["finding_ids"]:
                    s.add(
                        Event(
                            id=uid(),
                            user=user,
                            client=client,
                            project=pid,
                            action=n,
                            resource=fid,
                            time=now(),
                            result="ok",
                        )
                    )
            if write and (
                n.startswith("batch_") or n in ("resume_import", "retry_import")
            ):
                for item in out["items"]:
                    if item.get("id"):
                        s.add(
                            Event(
                                id=uid(),
                                user=user,
                                client=client,
                                project=pid,
                                action=n,
                                resource=item["id"],
                                time=now(),
                                result="ok",
                            )
                        )
            if n != "get_activity" and not private_view:
                s.add(
                    Event(
                        id=rid,
                        user=user,
                        client=client,
                        action=n,
                        project=pid,
                        resource=a.get("finding_id")
                        or a.get("import_id")
                        or a.get("attachment_id")
                        or a.get("export_id")
                        or out.get("export_id")
                        or out.get("attachment_id")
                        or a.get("report_id")
                        or out.get("id", pid),
                        time=now(),
                        result="partial_failure"
                        if out.get("failed")
                        or any(
                            i.get("error")
                            for i in out.get("items", [])
                            if isinstance(i, dict) and n.startswith("batch_")
                        )
                        else "ok",
                    )
                )
            return out
    except Error as e:
        e.body["request_id"] = rid
        raise
    except IntegrityError:
        raise Error("conflict", 409, request_id=rid) from None
    except ValueError, TypeError, KeyError, AttributeError, ZoneInfoNotFoundError:
        raise Error("invalid", 400, request_id=rid) from None
