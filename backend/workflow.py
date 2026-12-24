from .db import digest
import io, json, secrets, zipfile
from .storage import store
from .service import (
    Error,
    check,
    deepcopy,
    detach_planned,
    schedules,
    get,
    maximum,
    now,
    pack,
    require,
    safe,
    uid,
    version,
)


def check_selection(p, a):
    versions = a.get("expected_versions")
    if versions is None:
        return
    check(set(versions) == set(a["finding_ids"]), "selection_mismatch")
    for fid, expected in versions.items():
        current = get(p["findings"], fid)["version"]
        check(
            current == expected,
            "version_conflict",
            409,
            finding_id=fid,
            version=current,
        )


def snapshot(f):
    return dict(
        finding_id=f["id"],
        number=f["number"],
        revision=f["version"],
        data=deepcopy(f["revisions"][-1]),
        discoveries=deepcopy(f["discoveries"]),
        status="planned",
    )


def report(p, n, a, user, lead):
    reports = p["reports"]
    fs = p["findings"]
    if n == "record_written_report":
        ids = a["finding_ids"]
        check(0 < len(ids) <= 100 and len(ids) == len(set(ids)) and a["name"].strip())
        check_selection(p, a)
        stages_now = schedules(p)
        for fid in ids:
            f = get(fs, fid)
            require(f["assignee"] == user)
            check(
                stages_now.get(fid) not in ("drafted", "delivered"),
                "already_written",
                409,
            )
        detach_planned(p, set(ids), user, n, a["name"])
        planned = report(
            p,
            "create_report",
            {
                **a,
                "purpose": "regular",
                "round": 1
                + max(
                    (
                        r["round"]
                        for r in reports.values()
                        if r["purpose"] == "regular"
                        and any(
                            i["finding_id"] in ids and i["status"] == "delivered"
                            for i in r["items"]
                        )
                    ),
                    default=0,
                ),
            },
            user,
            lead,
        )
        return report(
            p,
            "update_report_status",
            dict(
                report_id=planned["id"],
                expected_version=planned["version"],
                status="drafted",
            ),
            user,
            lead,
        )
    if n == "list_reports":
        rows = []
        for r in reports.values():
            states = [i["status"] for i in r["items"]]
            rows.append(
                dict(
                    **pack(
                        r,
                        "id",
                        "name",
                        "purpose",
                        "owner",
                        "version",
                        "cancelled",
                        "round",
                    ),
                    created_at=r["history"][0]["time"]
                    if r.get("history")
                    else r.get("created_at"),
                    count=len(states),
                    states=states,
                    counts={
                        k: states.count(k) for k in ("planned", "drafted", "delivered")
                    },
                )
            )
        return dict(items=rows)
    if n == "create_report":
        check(a["name"].strip() and a.get("round", 1) > 0)
        owner = a.get("owner", user)
        require(owner in p["members"])
        rid = uid()
        r = reports[rid] = dict(
            id=rid,
            name=a["name"],
            purpose=a["purpose"],
            owner=owner,
            round=a.get("round", 1),
            items=[],
            version=0,
            cancelled=False,
            history=[],
        )
    else:
        r = get(reports, a["report_id"])
        if n == "get_report":
            return r
        version(r, a)
        check(
            not r["cancelled"]
            and (not r["items"] or any(i["status"] != "delivered" for i in r["items"])),
            "locked",
            409,
        )
    items = r["items"]
    ids = a.get("finding_ids", [])
    if n in ["create_report", "add_report_items"]:
        check_selection(p, a)
        check(len(items) + len(ids) <= 100)
        for fid in ids:
            f = get(fs, fid)
            check(
                not f["archived"]
                and not f["merged_into"]
                and all(i["finding_id"] != fid for i in items)
            )
            if r["purpose"] == "regular":
                for other in reports.values():
                    if other["purpose"] == "regular":
                        for i in other["items"]:
                            if i["finding_id"] == fid and (
                                not other["cancelled"] or i["status"] == "delivered"
                            ):
                                check(
                                    i["status"] == "delivered"
                                    and r["round"] > other["round"],
                                    "scheduled",
                                    409,
                                )
            items.append(snapshot(f))
    if n == "remove_report_items":
        for fid in ids:
            i = get({x["finding_id"]: x for x in items}, fid)
            check(i["status"] != "delivered")
            items.remove(i)
    if n.startswith("update"):
        byid = {i["finding_id"]: i for i in items}
        if "order" in a:
            check(sorted(a["order"]) == sorted(byid))
            r["items"] = [byid[k] for k in a["order"]]
        changes = a.get("items", [])
        if a.get("status") == "cancelled":
            check(any(i["status"] != "delivered" for i in items) or not items)
            r["cancelled"] = True
        elif "status" in a:
            check(items, "invalid_transition", 409)
            changes = [
                dict(finding_id=k, status=a["status"])
                for k in byid
                if byid[k]["status"] != "delivered"
            ]
        stages = ["planned", "drafted", "delivered"]
        check(len(changes) == len({c["finding_id"] for c in changes}), "duplicate_item")
        for c in changes:
            check(
                set(c) <= {"finding_id", "status", "refresh", "expected_version"}
                and ("expected_version" not in c or c.get("refresh") is True)
                and ("status" in c or c.get("refresh") is True)
            )
            i = get(byid, c["finding_id"])
            old = i["status"]
            check(old != "delivered")
            if c.get("refresh") is True:
                check(old in stages[:2])
                if "expected_version" in c:
                    version(fs[i["finding_id"]], c)
                i.update(snapshot(fs[i["finding_id"]]))
                i["status"] = old
            st = c.get("status", old)
            check(st in stages)
            if r["purpose"] == "regular" and old == "planned" and st == "drafted":
                assigned = fs[i["finding_id"]]["assignee"]
                check(not assigned or assigned == user, "claimed_by_other", 409)
            delta = stages.index(st) - stages.index(old)
            check(
                delta in (0, 1) or (delta < 0 and a.get("reason", "").strip()),
                "invalid_transition",
                409,
            )
            if st == "delivered":
                require(a.get("confirm"))
                i["delivered_at"] = now()
            i["status"] = st
    r["version"] += 1
    r["history"].append(
        dict(
            user=user,
            time=now(),
            action=n,
            **pack(a, "reason", "status", "items", "finding_ids", "order"),
        )
    )
    return pack(r, "id", "version", "cancelled")


def ticket(p, b, user, kind):
    key = secrets.token_urlsafe(32)
    expires = now(10 / 1440)
    p["tickets"][digest(key.encode())] = dict(
        user=user, kind=kind, id=b["id"], expires=expires
    )
    return dict(
        url="/transfer/" + p["id"] + "/" + key,
        expires=expires,
        method="PUT" if kind == "upload" else "GET",
    )


def bundle(p, rows, output=False, progress=None):
    check(0 < len(rows) <= 100)
    manifest = dict(schema_version=1, items=[], missing=[])
    buffer = output or io.BytesIO()
    size = 0
    count = 0
    with zipfile.ZipFile(buffer, "w") as z:
        for i in rows:
            folder = i["number"] + "/"
            d = i["data"]
            entry = dict(
                **pack(i, "finding_id", "number", "revision"),
                sources=[x["source_ref"] for x in i["discoveries"]],
                attachments=[],
                missing=list(d["missing"]),
            )
            manifest["items"].append(entry)
            for name, raw in [
                ("content.md", d["content"].encode()),
                ("original.json", json.dumps(i, ensure_ascii=False).encode()),
            ]:
                size += len(raw)
                check(size <= maximum * 5, "quota", 413)
                if output:
                    z.writestr(folder + name, raw)
            for aid in d["attachment_ids"]:
                b = p["files"][aid]
                size += b["size"]
                count += 1
                check(size <= maximum * 5 and count <= 500, "quota", 413)
                try:
                    store.verify(b) if output else check(
                        store.path(b["id"]).is_file(), "missing_file", 409
                    )
                except Error:
                    entry["missing"].append(b["path"])
                    continue
                entry["attachments"].append(
                    pack(b, "path", "size", "sha256", "id", "media_type")
                )
                if output:
                    with z.open(folder + b["path"], "w") as dest:
                        store.copy(b, dest)
            manifest["missing"] += entry["missing"]
            if progress:
                progress(int(len(manifest["items"]) * 99 / len(rows)))
        if output:
            z.writestr(
                "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2)
            )
    return manifest


def transfer(p, n, a, user):
    files = p["files"]
    if n == "prepare_upload":
        safe(a["path"])
        check(len(files) < 10000, "quota", 413)
        check(0 <= a["size"] <= maximum and len(a["sha256"]) == 64, "quota", 413)
        check(
            sum(b["size"] for b in files.values()) + a["size"] <= maximum * 100,
            "quota",
            413,
        )
        k = uid()
        b = files[k] = dict(
            id=k,
            user=user,
            status="pending",
            expires=now(1),
            **pack(a, "path", "size", "media_type", "sha256"),
        )
        return dict(attachment_id=k, **ticket(p, b, user, "upload"))
    if n in ["complete_upload", "prepare_download"]:
        b = get(files, a["attachment_id"])
        if n == "complete_upload":
            require(user == b["user"])
            store.verify(b)
            b["status"] = "complete"
            return dict(attachment_id=b["id"])
        if not b.get("bound"):
            raise Error()
        return ticket(p, b, user, "download")
    if n == "get_export":
        job = get(p["exports"], a["export_id"])
        if job.get("status") == "ready" and (
            not store.path(job["id"] + ".zip").is_file() or job["expires"] < now()
        ):
            job.update(status="queued", progress=0)
        if not job.get("status"):
            job.update(status="queued", progress=0)
        if job["status"] != "ready":
            return pack(job, "status", "progress", "error")
        return dict(
            status="ready",
            progress=100,
            **job["manifest"],
            **ticket(p, job, user, "export"),
        )
    if n == "export_report":
        report = get(p["reports"], a["report_id"])
        if "expected_version" in a:
            version(report, a)
        rows = report["items"]
    else:
        check_selection(p, a)
        check(len(a["finding_ids"]) == len(set(a["finding_ids"])))
        rows = [snapshot(get(p["findings"], fid)) for fid in a["finding_ids"]]
    manifest = bundle(p, rows)
    k = uid()
    p["exports"][k] = dict(
        id=k, rows=deepcopy(rows), status="queued", progress=0, created_at=now()
    )
    return dict(export_id=k, missing=manifest["missing"])
