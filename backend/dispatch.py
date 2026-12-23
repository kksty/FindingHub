from .db import digest
from backend.db import Event, Receipt, engine, Session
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
        a = model.model_dump(mode="json", exclude_none=True)
        for k, v in model:
            if k in ("start", "end", "notified_at", "deadline") and v:
                a[k] = v.astimezone(UTC).isoformat()
        write = "idempotency_key" in a
        with Session(engine) as s, s.begin():
            u, t = auth(s, key)
            user = u.id
            require(t.scope == "web" if client == "web" else t.scope != "web")
            if write and n != "prepare_download":
                require(t.scope != "read")
            pid = a.get("project_id", "")
            if n == "create_project" and not a["name"].strip():
                raise Error("invalid", 400)
            private_view = n in ("list_views", "save_view", "delete_view")
            if pid:
                row = project(s, pid, user, write or n == "get_export")
                p = fetch(
                    s,
                    row,
                    keyword=n == "find_duplicates" or a.get("keyword", ""),
                    only_members=private_view
                    or n.endswith("_project")
                    or n == "get_activity",
                    files_only=n
                    in ("prepare_upload", "complete_upload", "prepare_download"),
                    job_id=a.get("export_id") if n == "get_export" else None,
                    skip_jobs=n != "get_export",
                    summary=n
                    in (
                        "search_findings",
                        "find_duplicates",
                        "get_statistics",
                        "get_activity",
                        "get_project",
                    ),
                )
                lead = p["members"][user] == "lead"
                if write and not private_view:
                    require(
                        (p["members"][user] != "reader" or n == "prepare_download")
                        and (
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
            if n == "get_context":
                out = dict(
                    user=user,
                    name=u.name,
                    admin=u.admin,
                    scope=t.scope,
                    max_bytes=maximum,
                    timezone="UTC",
                )
            elif n == "list_projects":
                out = dict(
                    items=[
                        dict(
                            **pack(header, "id", "name", "archived", "version"),
                            role=membership["role"],
                        )
                        for header, membership in mine(s, user)
                    ]
                )
            elif n == "create_project":
                pid = uid()
                p = dict(
                    id=pid,
                    name=a["name"],
                    version=1,
                    members={user: "lead"},
                    timezone="UTC",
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
            elif private_view:
                out = manage(s, n, user, a)
            elif n == "find_duplicates":
                out = find_duplicates(p["findings"], a)
            elif n == "search_findings":
                out = search(p, a, user)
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
                    contributions=sum(len(f["discoveries"]) for f in fs),
                    notified=sum(bool(f.get("notified_at")) for f in fs),
                )
                search(p, {}, user, counts=out)
            elif n == "get_activity":
                q = select(Event).where(Event.project == pid)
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
                return out
            if (
                pid
                and not private_view
                and n != "create_project"
                and (write or n == "get_export")
            ):
                save(s, row, p)
            if write:
                s.add(Receipt(id=h, hash=fingerprint, result=out))
            if write and n.startswith("batch_"):
                for item in out["items"]:
                    if "id" in item:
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
                        or a.get("report_id")
                        or out.get("id", pid),
                        time=now(),
                        result="ok",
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
