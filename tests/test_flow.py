import os, shutil, asyncio, subprocess, sys, time, io, zipfile
from concurrent.futures import ThreadPoolExecutor
import pytest, httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from backend.db import engine, Session, User, uid, issue, digest
from backend.catalog import catalog

url = "http://127.0.0.1:18765"


def headers(k):
    return {"Authorization": "Bearer " + k}


test_password = uid()


@pytest.fixture(scope="module")
def hub():
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.main:app",
            "--port",
            "18765",
            "--no-access-log",
        ],
        env={**os.environ, "ADMIN_PASSWORD": test_password},
    )
    try:
        with httpx.Client(base_url=url, trust_env=False) as c:
            for _ in range(100):
                try:
                    if c.get("/health").is_success:
                        break
                except httpx.HTTPError:
                    time.sleep(0.1)
            else:
                pytest.fail("startup")
            with Session(engine) as s, s.begin():
                users = [uid() for _ in range(3)]
                for u in users:
                    s.add(User(id=u, name=u))
                keys = [issue(s, u, "write", 1)["token"] for u in users]
                web = issue(s, users[0], "web", 1)["token"]

            def api(n, key=keys[0], code=200, **a):
                if "idempotency_key" in catalog[n].model_fields:
                    a.setdefault("idempotency_key", uid())
                group = (
                    "reports"
                    if "report" in n
                    else "exports"
                    if "export" in n
                    else "uploads"
                    if "load" in n
                    else "projects"
                    if "project" in n
                    else "findings"
                )
                r = c.post("/api/v1/" + group + "/" + n, json=a, headers=headers(key))
                assert r.status_code == code, (n, r.text)
                return r.json()

            pid = api("create_project", name="示例")["id"]
            assert c.post(
                "/api/v1/control/member",
                headers=headers(web),
                json=dict(project_id=pid, user=users[1], role="contributor"),
            ).is_success
            yield (
                c,
                users,
                keys,
                web,
                pid,
                lambda n, *args, **kw: api(n, *args, project_id=pid, **kw),
            )
    finally:
        proc.terminate()
        proc.wait()


async def remote(k, n, **a):
    async with (
        httpx.AsyncClient(headers=headers(k), trust_env=False) as client,
        streamable_http_client(url + "/mcp", http_client=client) as (r, w, _),
        ClientSession(r, w) as session,
    ):
        init = await session.initialize()
        print(init.protocolVersion)
        assert init.instructions and len((await session.list_tools()).tools) == len(
            catalog
        )
        result = await session.call_tool(n, a)
        assert not result.isError, result
        return result.structuredContent


def test_story(hub, tmp_path):
    c, users, (a, b, other), web, pid, api = hub
    rows = []
    for j in range(3, 8):
        raw = f"image{j}".encode()
        path = "插图/示例 1.png"
        up = api(
            "prepare_upload",
            path=path,
            size=len(raw),
            media_type="image/png",
            sha256=digest(raw),
        )
        assert c.put(up["url"], content=raw).is_success
        assert c.put(up["url"], content=raw).status_code == 404
        aid = api("complete_upload", attachment_id=up["attachment_id"])["attachment_id"]
        data = dict(
            content=f"订单 Sample {j} ![]({path})",
            attachment_ids=[aid],
            idempotency_key=str(j),
        )
        row = api("create_finding", **data)
        rows.append(row["id"])
        assert api("create_finding", **data) == row
        api("create_finding", content="different", idempotency_key=str(j), code=409)
    assert (
        asyncio.run(
            remote(b, "search_findings", project_id=pid, keyword="订单 sample")
        )["total"]
        == 5
    )
    asyncio.run(
        remote(
            b,
            "claim_finding",
            project_id=pid,
            finding_id=rows[0],
            expected_version=1,
            idempotency_key=uid(),
        )
    )
    assert (
        asyncio.run(
            remote(a, "search_findings", project_id=pid, mine=True, unclaimed=True)
        )["total"]
        == 4
    )
    for fid in rows[1:3]:
        api("claim_finding", finding_id=fid, expected_version=1)
    rid = api("create_report", name="一", purpose="regular", finding_ids=rows[1:3])[
        "id"
    ]
    api("update_finding", finding_id=rows[1], content="新版", expected_version=2)
    job = api("export_report", report_id=rid)
    info = asyncio.run(
        remote(a, "get_export", project_id=pid, export_id=job["export_id"])
    )
    assert c.get(info["url"], headers=headers(other)).status_code == 403
    z = zipfile.ZipFile(io.BytesIO(c.get(info["url"], headers=headers(a)).content))
    for j in [2, 3]:
        assert z.read(f"F-0000{j}/" + path) == f"image{j + 2}".encode()
        assert b"Sample" in z.read(f"F-0000{j}/content.md")
    assert api("search_findings", mine=True, unclaimed=True)["total"] == 2
    assert api("get_report", report_id=rid)["version"] == 1
    (tmp_path / "draft.txt").write_bytes(z.read("F-00002/content.md"))
    for i, st in enumerate(["drafted", "reviewed", "delivered"], 1):
        assert api("get_statistics")["delivered"] == 0
        api(
            "update_report_status",
            report_id=rid,
            status=st,
            expected_version=i,
            confirm=True,
        )
    assert api("get_statistics")["delivered"] == 2
    api("get_statistics", other, 404)
    api("get_export", other, 404, export_id=job["export_id"])
    api(
        "prepare_upload", code=400, path="../a", size=2, media_type="x", sha256="a" * 64
    )


def test_race(hub):
    c, users, keys, web, pid, api = hub
    fid = api("create_finding", content="race")["id"]

    def claim(k):
        return c.post(
            "/api/v1/findings/claim_finding",
            headers=headers(k),
            json=dict(
                project_id=pid,
                finding_id=fid,
                expected_version=1,
                idempotency_key=uid(),
            ),
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(claim, keys[:2])) == [200, 409]
    api("update_finding", code=409, finding_id=fid, expected_version=1, content="stale")


def test_merge(hub):
    c, users, keys, web, pid, api = hub
    x, y = [api("create_finding", k, content="duplicate")["id"] for k in keys[:2]]
    before = api("get_statistics")
    api(
        "merge_findings",
        finding_id=x,
        target_id=y,
        reason="fixture",
        confirm=True,
        expected_version=1,
    )
    after = api("get_statistics")
    assert (
        before["unique"] == after["unique"] + 1
        and before["contributions"] == after["contributions"]
    )
    api("undo_merge", finding_id=x, expected_version=2, reason="fixture")
    assert api("get_statistics")["unique"] == before["unique"]


def test_browser(hub):
    from playwright.sync_api import sync_playwright
    import sys

    c, users, keys, web, pid, api = hub
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome"
            if sys.platform == "win32" or shutil.which("google-chrome")
            else None
        )
        page = browser.new_page()
        page.set_default_timeout(4000)
        page.on("pageerror", lambda e: print(e))
        page.goto(url)
        page.get_by_text("使用 Web 令牌").click()
        page.get_by_placeholder("Web 访问令牌").fill(web)
        page.get_by_role("button", name="登录", exact=True).click()
        page.get_by_text("新增记录").click()
        page.get_by_placeholder("标题（可选）").fill("虚构资料")
        page.get_by_placeholder("只提交已选片段").fill("<script>example</script>")
        page.get_by_text("保存记录").click()
        page.get_by_text("虚构资料").first.click()
        page.get_by_text("<script>example</script>", exact=True).first.wait_for()
        browser.close()
    assert (
        asyncio.run(
            remote(keys[0], "search_findings", project_id=pid, keyword="虚构资料")
        )["total"]
        == 1
    )


def test_boundaries(hub):
    c, users, keys, web, pid, api = hub
    data = dict(content="urgent ![](missing.png)", notified_at="2026-12-01T01:00:00Z")
    row = api("create_finding", **data)
    assert row["missing"] == ["missing.png"]
    api("create_report", name="通报", purpose="urgent", finding_ids=[row["id"]])
    assert (
        api("search_findings", keyword="urgent", report_status="unscheduled")["total"]
        == 1
    )
    api("batch_create_findings", items=[dict(content="should rollback"), {}], code=400)
    assert api("search_findings", keyword="should rollback")["total"] == 0
    token = c.post(
        "/api/v1/control/issue", headers=headers(web), json={"scope": "read"}
    ).json()
    api("create_finding", token["token"], 403, content="denied")
    c.post("/api/v1/control/revoke", headers=headers(web), json={"id": token["id"]})
    api("search_findings", token["token"], 401)


def test_ticket_and_batch(hub):
    from backend.db import Project, now
    from sqlalchemy.orm.attributes import flag_modified

    c, users, keys, web, pid, api = hub
    raw = b"attachment only"
    up = api(
        "prepare_upload",
        path="only.txt",
        size=len(raw),
        media_type="text/plain",
        sha256=digest(raw),
    )
    assert c.put(up["url"], content=raw[:2]).status_code == 409
    assert c.put(up["url"], content=raw).is_success
    aid = api("complete_upload", attachment_id=up["attachment_id"])["attachment_id"]
    api("create_finding", attachment_ids=[aid])
    ticket = api("prepare_download", attachment_id=aid)
    with Session(engine) as s, s.begin():
        row = s.get(Project, pid)
        row.data["tickets"][digest(ticket["url"].split("/")[-1].encode())][
            "expires"
        ] = now(-1)
        flag_modified(row, "data")
    assert c.get(ticket["url"], headers=headers(keys[0])).status_code == 404
    items = [{"content": "batch-only"}, {"content": "  "}]
    api("batch_create_findings", items=items, dry_run=True, partial=True)
    assert not api("search_findings", keyword="batch-only")["total"]
    result = api("batch_create_findings", items=items, partial=True)
    assert "id" in result["items"][0] and "error" in result["items"][1]
    assert api("search_findings", keyword="batch-only")["total"] == 1


def test_admin_login(hub):
    c = hub[0]
    assert (
        c.post(
            "/api/v1/login", json={"username": "admin", "password": "incorrect"}
        ).status_code
        == 401
    )
    response = c.post(
        "/api/v1/login", json={"username": "admin", "password": test_password}
    )
    h = {**headers(response.json()["token"]), "X-Client": "web"}
    assert c.post("/api/v1/findings/get_context", headers=h, json={}).json()["admin"]
    assert c.post("/api/v1/control/logout", headers=h, json={}).is_success
    assert c.post("/api/v1/findings/get_context", headers=h, json={}).status_code == 401
