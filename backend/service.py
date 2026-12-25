import os
import re
import unicodedata
from copy import deepcopy
from pathlib import Path
from datetime import datetime, UTC, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from .catalog import ASSET_FIELDS, catalog
from .searching import EXTENDED, signals, matches_query, asset_test
from .references import images
from .repository import page_offset, tables
from .db import Project, Token, User, now, uid, token_hash

root = Path(os.getenv("DATA_DIR", "data"))
root.mkdir(exist_ok=True)
maximum = int(os.getenv("MAX_BYTES", 25000000))


class Error(Exception):
    def __init__(self, code="not_found", status=404, **detail):
        self.status = status
        self.body = dict(
            code=code, message=code, retryable=status in [409, 429], **detail
        )


def check(ok, code="invalid", status=400, **detail):
    if not ok:
        raise Error(code, status, **detail)


def require(ok):
    check(ok, "forbidden", 403)


def get(m, k):
    if k not in m:
        raise Error()
    return m[k]


def auth(s, key):
    if isinstance(key, tuple):
        from .main import valid_password

        user, password = key
        u = s.get(User, user)
        if not valid_password(s, user, password) or not u or u.disabled:
            raise Error("unauthorized", 401)
        return u, None
    check(key.startswith(("session.", "skill.")), "unauthorized", 401)
    skill = key.startswith("skill.")
    t = s.scalar(
        select(Token).where(
            Token.scope == ("skill" if skill else "session"),
            Token.hash == token_hash(key),
            Token.revoked.is_(None),
            Token.expires.is_(None) if skill else Token.expires > now(),
        )
    )
    if not t or not (u := s.get(User, t.user)) or u.disabled:
        raise Error("unauthorized", 401)
    return u, t


def project(s, pid, user, lock=True):
    q = select(Project).where(Project.id == pid)
    p = s.scalar(q.with_for_update(read=not lock))
    m = tables["memberships"]
    if (
        not p
        or not s.get(User, user).admin
        and not s.scalar(select(m.c.key).where(m.c.project_id == pid, m.c.key == user))
    ):
        raise Error()
    return p


def pack(d, *names):
    return {k: d.get(k) for k in names}


def version(f, a):
    check(
        f["version"] == a["expected_version"],
        "version_conflict",
        409,
        **pack(f, "version", "assignee"),
    )


def safe(path):
    check(0 < len(path) < 240 and not re.search(r'[\\:*?"<>|\x00-\x1f]', path))
    for part in path.split("/"):
        check(
            part
            and not part.endswith((" ", "."))
            and not re.match(r"(?i)^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", part)
        )
    check(path.split("/")[0].lower() not in ["content.md", "original.json"])
    return unicodedata.normalize("NFC", path).casefold()


def check_attachment_paths(paths):
    names = {safe(path) for path in paths}
    check(len(names) == len(paths), "path_collision")
    for name in names:
        while "/" in name:
            name = name.rsplit("/", 1)[0]
            check(name not in names, "path_collision")


def schedules(p):
    result = {}
    for report in p["reports"].values():
        if report["purpose"] != "regular":
            continue
        for item in report["items"]:
            key = item["finding_id"]
            if item["status"] == "delivered":
                result.setdefault(key, "delivered")
            elif not report["cancelled"]:
                # At most one open regular round per finding. It takes precedence over history.
                result[key] = item["status"]
    return result


def detach_planned(p, ids, user, action, reason=None):
    """Return only unfinished regular work. Preserve the previous plan in its history."""
    for report in p["reports"].values():
        if report["purpose"] != "regular" or report["cancelled"]:
            continue
        moved = [
            i
            for i in report["items"]
            if i["finding_id"] in ids and i["status"] == "planned"
        ]
        if not moved:
            continue
        report["items"] = [i for i in report["items"] if i not in moved]
        report["version"] += 1
        if not report["items"]:
            report["cancelled"] = True
        report["history"].append(
            dict(
                user=user,
                time=now(),
                action=action,
                reason=reason,
                items=[
                    pack(i, "finding_id", "number", "revision", "status") for i in moved
                ],
            )
        )


def schedule(p, f):
    return schedules(p).get(f["id"], "unscheduled")


def active(f):
    return f and not f["archived"] and not f["merged_into"]


def decisions(fs):
    # The most recent decision on the pair supersedes a suggestion in either direction.
    latest = {}
    for src in fs.values():
        if not active(src):
            continue
        for r in src["relations"]:
            if not active(fs.get(r["target_id"])):
                continue
            key = frozenset((src["id"], r["target_id"]))
            if key not in latest or latest[key][1]["time"] < r["time"]:
                latest[key] = (src["id"], r)
    return latest


def pending_pairs(fs):
    pending = {}
    for source, r in decisions(fs).values():
        if r["relation"] == "possible":
            pending.setdefault(source, []).append(r)
    return pending


def find_duplicates(fs, a):
    source = get(fs, a["finding_id"])
    check(active(source), "inactive_finding", 409)
    limit = a.get("limit", 20)
    check(1 <= limit <= 100)
    decided = decisions(fs)

    def normal(text):
        return " ".join(unicodedata.normalize("NFKC", text).casefold().split())

    def refs(f):
        return {
            d["source_ref"].strip() for d in f["discoveries"] if d.get("source_ref")
        }

    features = signals(source)
    sources = refs(source) - {""}
    tags = set(source["tags"]) - {""}
    title = normal(source["title"])
    body = source["content"].strip()
    results = []
    for f in fs.values():
        if (
            not active(f)
            or source["id"] == f["id"]
            or frozenset((source["id"], f["id"])) in decided
        ):
            continue
        reasons = []
        if body and body == f["content"].strip():
            reasons.append("正文相同")
        if sources & refs(f):
            reasons.append("来源相同")
        if (
            title
            and source["title"] != source["number"]
            and f["title"] != f["number"]
            and title == normal(f["title"])
        ):
            reasons.append("标题相同")
        other = signals(f)
        common = [k for k, v in features.items() if v & other[k]]
        if len(common) >= 2 or "根因" in common or reasons:
            reasons.extend(k + "相同" for k in common)
        shared = sorted(tags.intersection(f["tags"]))
        if shared:
            reasons.append("共同标签 · " + "、".join(shared[:3]))
        if reasons:
            rank = (len(reasons) - bool(shared), len(shared), f["created_at"], f["id"])
            results.append(
                (
                    rank,
                    dict(
                        **pack(f, "id", "number", "title", "version"), reasons=reasons
                    ),
                )
            )
    results.sort(key=lambda pair: pair[0], reverse=True)
    return dict(
        items=[item for _, item in results[:limit]],
        total=len(results),
        version=source["version"],
    )


def check_search_range(model):
    if model.asset:
        try:
            asset_test(model.asset)
        except ValueError:
            raise Error("invalid_asset", 400) from None
    if model.start is not None or model.end is not None:
        check(not model.period, "conflicting_range")
    if model.start is not None and model.end is not None:
        check(model.start < model.end, "invalid_range")


def note_fields(f):
    return dict(
        note=f.get("note") or "",
        note_version=f.get("note_version") or 0,
        note_by=f.get("note_by"),
        note_at=f.get("note_at"),
    )


def asset_links(f):
    return {field: f.get(field) or [] for field in ASSET_FIELDS.values()}


def search(p, a, user, counts=None, lead=False):
    pending = (
        pending_pairs(p["findings"])
        if counts is not None or a.get("queue") == "duplicate"
        else {}
    )
    batch = get(p["reports"], a["report_id"]) if "report_id" in a else None
    regular = schedules(p)
    by_finding = (
        {i["finding_id"]: i["status"] for i in batch["items"]} if batch else regular
    )
    bounds = {}
    if a.get("period"):
        local = datetime.now(ZoneInfo(p["timezone"])).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        if a["period"] == "month":
            start = local.replace(day=1)
            end = (start + timedelta(days=32)).replace(day=1)
        elif a["period"] == "week":
            start = local - timedelta(days=local.weekday())
            end = start + timedelta(days=7)
        else:
            start, end = local, local + timedelta(days=1)
        bounds = dict(
            start=start.astimezone(UTC).isoformat(),
            end=end.astimezone(UTC).isoformat(),
            timezone=p["timezone"],
        )
        a = {**a, **bounds}
    tags = {tag.strip() for tag in a.get("tags", []) if tag.strip()}
    current, soon, cutoff = now(), now(2), now(-7)
    if counts is not None:
        counts["workload"] = {}
        counts.update(
            dict.fromkeys(
                (
                    "unique",
                    "delivered",
                    "unscheduled",
                    "available",
                    "writing",
                    "stale",
                    "claimed",
                    "incoming",
                    "review",
                    "duplicate",
                    "due",
                    "retest",
                    "overdue",
                    "incomplete",
                ),
                0,
            )
        )
    folder = a.get("folder")
    links = {field: a[k].casefold() for k, field in ASSET_FIELDS.items() if k in a}
    match = matches_query(a, p["files"]) if any(a.get(k) for k in EXTENDED) else None
    rows = []
    children = {}
    need_sources = any(k in a for k in ("mine", "source_ref", "discovered_by"))
    for child in p["findings"].values() if need_sources else ():
        if child["merged_into"]:
            children.setdefault(child["merged_into"], []).append(child)
    for f in p["findings"].values():
        if not a.get("include_archived") and (f["archived"] or f["merged_into"]):
            continue
        ds = (
            f["discoveries"]
            + [d for child in children.get(f["id"], []) for d in child["discoveries"]]
            if need_sources
            else ()
        )
        status = by_finding.get(f["id"], "unscheduled")
        if a.get("mine") and (
            status != "unscheduled"
            or not any(user in [d["submitted_by"], d["discovered_by"]] for d in ds)
        ):
            continue
        if a.get("unclaimed") and f["assignee"]:
            continue
        if any(k in a and a[k] != f[k] for k in ["created_by", "assignee"]):
            continue
        if any(
            k in a and not any(d[k] == a[k] for d in ds)
            for k in ["source_ref", "discovered_by"]
        ):
            continue
        if tags and not tags.issubset(tag.strip() for tag in f["tags"]):
            continue
        if folder is not None:
            path = f.get("folder") or ""
            if path != folder and not (folder and path.startswith(folder + "/")):
                continue
        if links and any(
            not any(item.casefold() == target for item in f.get(field) or [])
            for field, target in links.items()
        ):
            continue
        if match and not match(f):
            continue
        if (
            not match
            and a.get("keyword")
            and (
                a["keyword"].casefold()
                not in (
                    f["title"] + " " + f.get("content", "") + " " + f["number"]
                ).casefold()
            )
        ):
            continue
        if not a.get("start", "") <= f["created_at"] < a.get("end", "~"):
            continue
        if a.get("report_status", status) != status:
            continue
        if batch and f["id"] not in by_finding:
            continue
        deadline = f.get("deadline")
        writing = regular.get(f["id"], "unscheduled") in (
            "unscheduled",
            "planned",
        ) and active(f)
        stale = bool(
            writing
            and f["assignee"]
            and f.get("claimed_at")
            and f["claimed_at"] <= cutoff
        )
        if counts is not None or a.get("queue"):
            queues = dict(
                available=writing and not f["assignee"],
                writing=writing and bool(f["assignee"]),
                delivered=status == "delivered",
                stale=stale and (lead or f["assignee"] == user),
                claimed=writing and f["assignee"] == user,
                incoming=writing and f["assignee"] == user and bool(f.get("handoff")),
                review=status == "drafted",
                duplicate=f["id"] in pending,
                due=deadline
                and current <= deadline < soon
                and not f.get("notified_at"),
                overdue=deadline and deadline < current and not f.get("notified_at"),
                retest=f["retest_pending"]
                if f.get("retest_pending") is not None
                else "待复测" in f["tags"] and not f["retests"],
                incomplete=bool(f.get("missing")),
                pending=status != "delivered",
                unscheduled=status == "unscheduled",
            )
            if counts is not None:
                counts["unique"] += 1
                if queues["writing"]:
                    owner = f["assignee"]
                    workload = counts["workload"]
                    workload[owner] = workload.get(owner, 0) + 1
                for key, included in queues.items():
                    if key in counts and included:
                        counts[key] += 1
                continue
            if not queues.get(a.get("queue"), not a.get("queue")):
                continue
        rows.append((f, status, stale))
    rows.sort(
        key=lambda x: (x[0]["created_at"], x[0]["id"]), reverse=a.get("sort") != "asc"
    )
    limit = a.get("limit", 20)
    check(1 <= limit <= 100)
    start = page_offset(a, len(rows), limit)
    if "cursor" in a:
        start = next(
            (i + 1 for i, (f, _, _) in enumerate(rows) if f["id"] == a["cursor"]), 0
        )
        check(start, "invalid_cursor")
    page = [
        dict(
            **pack(
                f,
                "id",
                "title",
                "number",
                "version",
                "assignee",
                "created_at",
                "tags",
                "archived",
                "merged_into",
                "deadline",
                "notified_at",
            ),
            folder=f.get("folder") or "",
            **asset_links(f),
            **note_fields(f),
            report_status=status,
            writing_status=regular.get(f["id"], "unscheduled"),
            claimed_at=f.get("claimed_at"),
            handoff=f.get("handoff") if f["assignee"] == user else None,
            stale=stale,
            attachment_count=len(f["attachment_ids"]),
            missing_count=len(f.get("missing", [])),
        )
        for f, status, stale in rows[start : start + limit]
    ]
    return dict(
        **bounds,
        items=page,
        total=len(rows),
        next_cursor=page[-1]["id"] if start + limit < len(rows) else None,
    )


def finding(p, n, a, user, lead):
    fs = p["findings"]
    files = p["files"]
    if n.startswith("batch_"):
        check(0 < len(a["items"]) <= 100)
        op = n[6:-1] if n != "batch_manage_findings" else a["action"] + "_finding"
        results = []
        for row in a["items"]:
            ref = row.get("client_ref")
            sub = {
                k: v
                for k, v in row.items()
                if k not in ("project_id", "client_ref", "idempotency_key")
            }
            before = deepcopy(dict(p)) if a.get("partial") else None
            try:
                model = catalog[op](**sub, project_id=p["id"], idempotency_key="batch")
                values = model.model_dump(mode="json", exclude_none=True)
                for key in ("deadline", "notified_at"):
                    if key in values:
                        values[key] = getattr(model, key).astimezone(UTC).isoformat()
                out = finding(p, op, values, user, lead)
            except (ValueError, Error) as e:
                if not before:
                    raise
                p.update(before)
                out = dict(error=e.body if isinstance(e, Error) else "invalid")
            results.append(dict(client_ref=ref, **out))
        return dict(items=results)
    new = n == "create_finding"
    if new:
        fid = uid()
        num = f"F-{len(fs) + 1:05}"
        f = fs[fid] = dict(
            id=fid,
            number=num,
            title=num,
            content="",
            folder="",
            metadata={},
            tags=[],
            attachment_ids=[],
            missing=[],
            created_by=user,
            created_at=now(),
            version=0,
            assignee=None,
            archived=None,
            merged_into=None,
            discoveries=[],
            relations=[],
            retests=[],
            revisions=[],
        )
    else:
        fid = a["finding_id"]
        f = get(fs, fid)
        if n == "get_finding":
            current = [
                {
                    **relation,
                    "source_id": source,
                    "peer_id": next(key for key in pair if key != fid),
                }
                for pair, (source, relation) in decisions(fs).items()
                if fid in pair
            ]
            return dict(
                **(
                    f
                    | asset_links(f)
                    | note_fields(f)
                    | {"folder": f.get("folder") or ""}
                ),
                writing_status=schedule(p, f),
                current_relations=current,
                pending_duplicates=[
                    r
                    for r in current
                    if r["source_id"] == fid and r["relation"] == "possible"
                ],
                merged_sources=[
                    pack(x, "id", "number", "discoveries", "attachment_ids")
                    for x in fs.values()
                    if x["merged_into"] == fid
                ],
                report_history=[
                    dict(
                        **pack(r, "id", "name", "purpose", "cancelled", "owner"),
                        **pack(item, "revision", "status", "delivered_at"),
                    )
                    for r in p["reports"].values()
                    for item in r["items"]
                    if item["finding_id"] == fid
                ],
                reports=[
                    r["name"]
                    for r in p["reports"].values()
                    if any(i["finding_id"] == fid for i in r["items"])
                ],
                attachments=[
                    pack(files[i], "id", "path", "size", "sha256")
                    for i in f["attachment_ids"]
                ],
            )
        if n.startswith("list_"):
            return dict(
                items=[
                    pack(files[i], "id", "path", "size", "sha256")
                    for i in f["attachment_ids"]
                ]
                if n == "list_attachments"
                else f[n[5:]]
            )
        version(f, a)
    if new or n == "set_finding_note":
        current = note_fields(f)
        if not new:
            check(
                current["note_version"] == a["expected_note_version"],
                "note_conflict",
                409,
            )
        note = a.get("note", "").strip()
        if note != current["note"]:
            f.update(
                note=note,
                note_version=current["note_version"] + 1,
                note_by=user,
                note_at=now(),
            )
        if not new:
            return dict(id=fid, version=f["version"], **note_fields(f))
    if n in ("claim_finding", "assign_finding", "release_finding"):
        check(schedule(p, f) in ("unscheduled", "planned"), "already_written", 409)
        if n == "claim_finding":
            check(
                not f["assignee"] and active(f),
                "already_claimed",
                409,
                **pack(f, "assignee", "version"),
            )
            f["assignee"] = user
            f.pop("handoff", None)
        elif n == "release_finding":
            check(f["assignee"], "not_claimed", 409)
            require(f["assignee"] == user or (lead and a.get("reason", "").strip()))
            detach_planned(p, {fid}, user, n, a.get("reason"))
            f["assignee"] = None
            f.pop("handoff", None)
        else:
            require(lead or f["assignee"] == user)
            check(
                active(f)
                and a["reason"].strip()
                and a["assignee"] in p["members"]
                and a["assignee"] != f["assignee"]
            )
            f["handoff"] = dict(
                previous_assignee=f["assignee"],
                by=user,
                reason=a["reason"].strip(),
                time=now(),
            )
            f["assignee"] = a["assignee"]
        f["claimed_at"] = now() if f["assignee"] else None
    if n in ["restore_finding", "archive_finding"]:
        f["archived"] = now() if n.startswith("archive") else None
    keys = [
        "folder",
        *ASSET_FIELDS.values(),
        "title",
        "content",
        "metadata",
        "tags",
        "attachment_ids",
        "missing",
        "deadline",
        "notified_at",
        "retest_pending",
    ]
    if n == "restore_revision":
        old = get({x["version"]: x for x in f["revisions"]}, a["revision"])
        f.update(pack(old, *keys))
        f["folder"] = old.get("folder") or ""
        for field in ASSET_FIELDS.values():
            f[field] = old.get(field) or []
        f["manual_missing"] = (
            old["manual_missing"]
            if "manual_missing" in old
            else sorted(set(f["missing"]) - images(f["content"]))
        )
    if new or n == "update_finding":
        manual = (
            f["manual_missing"]
            if "manual_missing" in f
            else set(f["missing"]) - images(f["content"])
        )
        f.update({k: a[k] for k in keys if k in a})
        for field in ASSET_FIELDS.values():
            if field in a or new:
                unique = {}
                for value in a.get(field, []):
                    unique.setdefault(value.casefold(), value)
                f[field] = list(unique.values())
        for key in ("deadline", "notified_at"):
            if a.get("clear_" + key):
                check(key not in a)
                f[key] = None
        f["title"] = f["title"].strip() or f["number"]
        check(len(f["title"]) <= 240)
        check(
            f["title"] != f["number"] or f["content"].strip() or f["attachment_ids"],
            "empty_finding",
        )
        check(len(f["attachment_ids"]) <= 500)
        paths = []
        for i in f["attachment_ids"]:
            b = get(files, i)
            check(
                b["status"] == "complete"
                and (
                    b.get("bound") == fid or (not b.get("bound") and b["user"] == user)
                ),
                "attachment_incomplete",
                409,
            )
            paths.append(b["path"])
        check_attachment_paths(paths)
        for i in f["attachment_ids"]:
            files[i]["bound"] = fid
        attached = set(paths)
        f["manual_missing"] = sorted(set(a.get("missing", manual)) - attached)
        f["missing"] = sorted(
            (set(f["manual_missing"]) | images(f["content"])) - attached
        )
    if n == "add_discovery":
        check(a["content"].strip())
    if new or n == "add_discovery":
        check(len(a.get("source_ref", "")) <= 512)
        f["discoveries"].append(
            dict(
                id=uid(),
                submitted_by=user,
                time=now(),
                **pack(a, "source_ref", "discovered_by", "content", "attachment_ids"),
            )
        )
    if n in ["link_findings", "merge_findings"]:
        target = get(fs, a["target_id"])
        check(target != f and a["reason"].strip())
        if "expected_target_version" in a:
            check(
                target["version"] == a["expected_target_version"],
                "version_conflict",
                409,
                version=target["version"],
            )
        check(not f["merged_into"] and not target["merged_into"], "already_merged", 409)
        check(active(f) and active(target), "inactive_finding", 409)
        if n == "merge_findings":
            check(
                not any(x["merged_into"] == fid for x in fs.values()),
                "has_merged_sources",
                409,
            )
            check(schedule(p, f) in ["unscheduled", "delivered"], "scheduled", 409)
            if a.get("dry_run"):
                return dict(
                    source=fid,
                    target=target["id"],
                    contributions=len(f["discoveries"]),
                    attachments=f["attachment_ids"],
                    target_version=target["version"],
                    reports=[
                        r["name"]
                        for r in p["reports"].values()
                        if any(item["finding_id"] == fid for item in r["items"])
                    ],
                )
            check(a.get("confirm"))
            f["merged_into"] = target["id"]
        f["relations"] = [
            r for r in f["relations"] if r["target_id"] != target["id"]
        ] + [
            dict(
                target_id=target["id"],
                reason=a["reason"],
                relation=a.get("relation", "merged"),
                user=user,
                time=now(),
            )
        ]
    if n == "undo_merge":
        check(f["merged_into"] and a["reason"].strip())
        f["relations"] = [r for r in f["relations"] if r["relation"] != "merged"]
        f["merged_into"] = None
    if n == "add_retest":
        check(set(a.get("evidence", [])) <= set(f["attachment_ids"]))
        check(a["conclusion"].strip())
        f["retest_pending"] = a.get("retest_pending", False)
        f["retests"].append(
            dict(
                id=uid(),
                user=user,
                time=now(),
                **pack(a, "conclusion", "notes", "evidence"),
            )
        )
    f["version"] += 1
    f["revisions"].append(
        deepcopy(
            dict(
                **pack(
                    f,
                    *keys,
                    "manual_missing",
                    "version",
                    "assignee",
                    "archived",
                    "merged_into",
                ),
                user=user,
                time=now(),
                action=n,
                reason=a.get("reason"),
                source_version=a.get("revision"),
                relations=deepcopy(f["relations"]),
            )
        )
    )
    return pack(f, "id", "number", "version", "missing", "assignee", "claimed_at")
