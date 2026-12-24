"""Project-locked import checkpoints. A chunk and its findings commit together."""

import unicodedata
from sqlalchemy import insert, select, update
from .db import User
from .repository import imports
from .service import Error, active, check, finding, get, now, pack, uid, images
from .storage import store


def evidence(p, a):
    check(("report_id" in a) != ("finding_ids" in a))
    if "report_id" in a:
        records = [
            (i["finding_id"], i["data"])
            for i in get(p["reports"], a["report_id"])["items"]
            if i["status"] != "cancelled"
        ]
    else:
        check(0 < len(a["finding_ids"]) <= 500)
        records = [(k, get(p["findings"], k)) for k in a["finding_ids"]]
    rows = []
    for fid, f in records:
        problems = []
        paths = set()
        for k in f["attachment_ids"]:
            b = p["files"].get(k)
            if not b or b.get("status") != "complete" or b.get("bound") != fid:
                problems.append(dict(code="attachment_incomplete", id=k))
                continue
            paths.add(b["path"])
            try:
                store.verify(b)
            except (Error, OSError) as exc:
                problems.append(
                    dict(
                        code=exc.body["code"]
                        if isinstance(exc, Error)
                        else "unreadable",
                        path=b["path"],
                    )
                )
        for path in sorted((set(f["missing"]) | images(f["content"])) - paths):
            problems.append(dict(code="missing_reference", path=path))
        rows.append(
            dict(
                id=fid,
                number=p["findings"][fid]["number"],
                current_version=p["findings"][fid]["version"],
                version=f["version"],
                title=f["title"],
                issues=problems,
                ready=not problems,
            )
        )
    return dict(items=rows, ready=bool(rows) and all(r["ready"] for r in rows))


def apply_row(p, item, user):
    item = {k: v for k, v in item.items() if k != "source_row"}
    # A failed create must never bind a file or consume a finding number.
    files = (
        {
            k: dict(p["files"][k])
            for k in item.get("attachment_ids", [])
            if isinstance(k, str) and k in p["files"]
        }
        if isinstance(item.get("attachment_ids", []), list)
        else {}
    )
    trial = {**p, "files": files, "findings": p["findings"].copy()}
    result = finding(
        trial, "batch_create_findings", dict(items=[item]), user, user == "admin"
    )["items"][0]
    p["files"].update(files)
    f = trial["findings"][result["id"]]
    p["findings"][f["id"]] = f
    return f


def signals(f):
    if f["title"] != f["number"]:
        yield (
            "标题",
            " ".join(unicodedata.normalize("NFKC", f["title"]).casefold().split()),
        )
    yield "正文", f["content"].strip()
    for d in f["discoveries"]:
        yield "来源", (d.get("source_ref") or "").strip()


def preview(p, items, user):
    hits = {}
    for f in p["findings"].values():
        if active(f):
            for k in signals(f):
                if k[1]:
                    hits.setdefault(k, f["number"])
    rows = []
    for i, item in enumerate(items, 1):
        row = dict(
            row=i,
            client_ref=item.get("client_ref"),
            source_ref=item.get("source_ref"),
            title=item.get("title"),
            duplicates=[],
            missing=[],
        )
        rows.append(row)
        try:
            f = apply_row(p, item, user)
        except (Error, ValueError, TypeError) as e:
            if isinstance(item.get("attachment_ids"), list):
                row["missing"] = [
                    k
                    for k in item["attachment_ids"]
                    if isinstance(k, str)
                    and p["files"].get(k, {}).get("status") != "complete"
                ]
            row.update(
                status="invalid",
                error=e.body["code"] if isinstance(e, Error) else "invalid",
            )
            continue
        for k in signals(f):
            if not k[1]:
                continue
            if k in hits:
                row["duplicates"].append(k[0] + "相同 · " + hits[k])
            hits.setdefault(k, f"第{i}行")
        row.update(
            title=f["title"],
            status="duplicate" if row["duplicates"] else "new",
            missing=f["missing"],
        )
    return dict(items=rows)


def summary(job):
    rows = job["items"]
    counts = {
        k: sum(r["status"] == k for r in rows) for k in ("done", "pending", "failed")
    }
    return dict(
        **pack(job, "id", "source", "user", "created", "updated", "client"),
        **counts,
        total=len(rows),
        progress=100 * counts["done"] // len(rows),
        status="pending"
        if counts["pending"]
        else "failed"
        if counts["failed"]
        else "done",
    )


def manage_import(s, p, n, a, user, client):
    pid = p["id"]
    q = select(imports.c.data).where(imports.c.project_id == pid)
    if not s.get(User, user).admin:
        q = q.where(imports.c.username == user)
    if n == "list_imports":
        return dict(
            items=[
                summary(j)
                for j in s.scalars(q.order_by(imports.c.updated.desc()).limit(100))
            ]
        )
    if n in ("preview_import", "create_import"):
        items = a["items"]
        check(0 < len(items) <= 500)
        check(
            all(
                type(x.get("source_row", 1)) is int and x.get("source_row", 1) > 0
                for x in items
            )
        )
        if n == "preview_import":
            return preview(p, items, user)
        source = a["source"].strip()
        check(0 < len(source) <= 512)
        job = dict(
            id=uid(),
            source=source,
            user=user,
            client=client,
            created=now(),
            updated=now(),
            items=[
                dict(
                    row=i,
                    source_row=item.get("source_row", i),
                    input={k: v for k, v in item.items() if k != "source_row"},
                    status="pending",
                    attempts=0,
                )
                for i, item in enumerate(items, 1)
            ],
        )
        s.execute(
            insert(imports).values(
                id=job["id"],
                project_id=pid,
                username=user,
                updated=job["updated"],
                data=job,
            )
        )
        return summary(job)
    job = s.scalar(q.where(imports.c.id == a["import_id"]))
    check(job, "not_found", 404)
    if n == "get_import":
        return dict(**summary(job), items=job["items"])
    retry = n == "retry_import"
    selected = set()
    if "items" in a:
        check(0 < len(a["items"]) <= 20)
    for patch in a.get("items", []):
        idx = patch.get("row")
        check(type(idx) == int and 1 <= idx <= len(job["items"]))
        check(idx not in selected and "source_row" not in patch)
        selected.add(idx)
        r = job["items"][idx - 1]
        check(r["status"] == "failed")
        r["input"] = {k: v for k, v in patch.items() if k != "row"}
    target = "failed" if retry else "pending"
    rows = sorted(
        (
            r
            for r in job["items"]
            if r["status"] == target and (not selected or r["row"] in selected)
        ),
        key=lambda r: r["attempts"],
    )[:20]
    results = []
    for r in rows:
        r["attempts"] += 1
        item = r["input"]
        r.update(user=user, time=now(), client=client)
        try:
            f = apply_row(p, item, user)
            f["discoveries"][0].update(
                import_id=job["id"],
                source=job["source"],
                row=r.get("source_row", r["row"]),
                client_ref=item.get("client_ref"),
            )
            r.update(
                status="done",
                id=f["id"],
                number=f["number"],
                version=f["version"],
                missing=f["missing"],
            )
            r.pop("error", None)
        except (ValueError, TypeError, Error) as e:
            r.update(
                status="failed",
                error=e.body["code"] if isinstance(e, Error) else "invalid",
            )
        results.append(
            dict(
                **pack(
                    r,
                    "row",
                    "source_row",
                    "id",
                    "number",
                    "version",
                    "missing",
                    "status",
                    "error",
                ),
                client_ref=item.get("client_ref"),
            )
        )
    job["updated"] = now()
    s.execute(
        update(imports)
        .where(imports.c.id == job["id"])
        .values(data=job, updated=job["updated"])
    )
    return dict(**summary(job), items=results)
