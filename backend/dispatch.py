from .db import digest
from backend.db import Event, Receipt, engine, Session
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from sqlalchemy.orm.attributes import flag_modified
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


def execute(n, args, key, client):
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
            if write:
                require(t.scope != "read")
            pid = a.get("project_id", "")
            if n == "create_project" and not a["name"].strip():
                raise Error("invalid", 400)
            if pid:
                row = project(s, pid, user, write or n == "get_export")
                p = row.data
                lead = p["members"][user] == "lead"
                if write:
                    require(
                        p["members"][user] != "reader"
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
                            **pack(x.data, "id", "name", "archived", "version"),
                            role=x.data["members"][user],
                        )
                        for x in s.scalars(select(Project))
                        if user in x.data["members"]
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
                s.add(Project(id=pid, data=p))
                out = pack(p, "id", "version", "name")
            elif not pid:
                raise Error()
            elif n.endswith("_project"):
                if write:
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
            elif n == "search_findings":
                out = search(p, a, user)
            elif n == "get_statistics":
                fs = list(p["findings"].values())
                out = dict(
                    unique=search(p, {}, user)["total"],
                    contributions=sum(len(f["discoveries"]) for f in fs),
                    notified=sum(bool(f.get("notified_at")) for f in fs),
                    delivered=search(p, dict(report_status="delivered"), user)["total"],
                    **{
                        q: search(p, dict(queue=q), user)["total"]
                        for q in [
                            "unscheduled",
                            "claimed",
                            "review",
                            "duplicate",
                            "due",
                            "retest",
                            "overdue",
                        ]
                    },
                )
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
            if pid and n != "create_project" and (write or n == "get_export"):
                flag_modified(row, "data")
            if write:
                s.add(Receipt(id=h, hash=fingerprint, result=out))
            if n != "get_activity":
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
