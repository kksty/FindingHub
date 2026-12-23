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
        import json

        assert json.loads(result.content[0].text) == result.structuredContent
        return result.structuredContent


def test_story(hub, tmp_path):
    c, users, (a, b, other), web, pid, api = hub
    rows = []
    mixed = [
        "local-private-" + str(i) if i < 3 else f"订单 Sample {i}" for i in range(8)
    ]
    for j, fragment in list(enumerate(mixed))[3:]:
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
            content=f"{fragment} ![]({path})",
            source_ref=f"fixture#{j + 1}",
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
    for _ in range(100):
        if info["status"] not in ("queued", "running"):
            break
        time.sleep(0.1)
        info = api("get_export", export_id=job["export_id"])
    assert info["status"] == "ready", info
    assert c.get(info["url"], headers=headers(other)).status_code == 403
    z = zipfile.ZipFile(io.BytesIO(c.get(info["url"], headers=headers(a)).content))
    assert not api("search_findings", keyword="local-private-")["total"]
    assert all(b"local-private-" not in z.read(name) for name in z.namelist())
    assert "local-private-" not in str(api("get_activity"))
    for j in [2, 3]:
        assert z.read(f"F-0000{j}/" + path) == f"image{j + 2}".encode()
        assert b"Sample" in z.read(f"F-0000{j}/content.md")
    assert api("search_findings", mine=True, unclaimed=True)["total"] == 2
    assert api("get_report", report_id=rid)["version"] == 1
    failed = subprocess.run([sys.executable, "-c", "raise SystemExit(1)"])
    assert (
        failed.returncode
        and api("get_report", report_id=rid)["items"][0]["status"] == "planned"
    )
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
    api(
        "export_findings",
        code=409,
        finding_ids=[rows[1]],
        expected_versions={rows[1]: 2},
    )
    api("export_report", code=409, report_id=rid, expected_version=1)
    assert api("get_report", report_id=rid)["version"] == 4
    api("get_statistics", other, 404)
    api("get_finding", other, 404, finding_id=rows[1])
    api("list_revisions", other, 404, finding_id=rows[1])
    api("prepare_download", other, 404, attachment_id=aid)
    api("get_report", other, 404, report_id=rid)
    api("search_findings", other, 404)
    api("get_activity", other, 404)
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


def test_browser(hub, tmp_path):
    from playwright.sync_api import sync_playwright
    import sys

    c, users, keys, web, pid, api = hub
    cross = api("create_finding", content="cross", title="跨入口旧标题")
    asyncio.run(
        remote(
            keys[0],
            "update_finding",
            project_id=pid,
            finding_id=cross["id"],
            expected_version=1,
            title="跨入口更新",
            idempotency_key=uid(),
        )
    )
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
        page.get_by_text("跨入口更新", exact=True).first.wait_for()
        page.get_by_label(cross["number"], exact=True).check()
        page.get_by_text("复制给 Agent", exact=True).click()
        import json

        raw = page.get_by_label("资料清单", exact=True).input_value()
        handoff = json.loads(raw)
        assert "跨入口更新" not in raw and web not in raw
        assert handoff["arguments"]["expected_versions"] == {cross["id"]: 2}
        page.keyboard.press("Escape")
        page.get_by_text("清空", exact=True).first.click()
        page.get_by_role("button", name="登记漏洞").click()
        page.get_by_placeholder("标题（可选）").fill("虚构资料")
        page.get_by_placeholder("只提交已选片段").fill("<script>example</script>")
        directory = tmp_path / "figures"
        directory.mkdir()
        (directory / "demo 1.txt").write_bytes(b"example fixture")
        page.locator("input[webkitdirectory]").set_input_files(str(directory))
        page.get_by_label("附件相对路径").wait_for()
        assert page.get_by_label("附件相对路径").input_value() == "figures/demo 1.txt"
        page.get_by_text("保存记录").click()
        page.get_by_text("虚构资料").first.click()
        page.get_by_text("<script>example</script>", exact=True).first.wait_for()
        page.get_by_text("对比其他记录", exact=True).click()
        page.get_by_text("浏览全部", exact=True).wait_for()
        page.get_by_placeholder("输入编号或标题").fill(cross["number"])
        page.get_by_role("button", name="查找", exact=True).click()
        page.locator(".compare-list button").filter(has_text="跨入口更新").click()
        page.locator(".pair > div > pre").filter(has_text="cross").wait_for()
        page.locator(".pair button").filter(has_text="demo 1.txt").click()
        page.get_by_text("example fixture", exact=True).wait_for()
        page.keyboard.press("Escape")
        page.get_by_text("关闭对比", exact=True).click()
        page.get_by_text("原始贡献", exact=False).first.click()
        page.get_by_text("补充来源", exact=True).click()
        page.get_by_placeholder("仅粘贴获准保存的原始片段").fill(
            "second independent source"
        )
        page.get_by_text("保存贡献", exact=True).click()
        page.locator(".el-drawer").wait_for(state="hidden")
        selected = api("search_findings", keyword="虚构资料")["items"][0]
        info = api("get_finding", finding_id=selected["id"])
        assert len(info["discoveries"]) == 2
        ticket = api("prepare_download", attachment_id=info["attachment_ids"][0])
        assert (
            c.get(ticket["url"], headers=headers(keys[0])).content == b"example fixture"
        )
        browser.close()
    result = asyncio.run(
        remote(keys[0], handoff["tool"], **handoff["arguments"], idempotency_key=uid())
    )
    assert result["export_id"]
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


def test_admin_login(hub, tmp_path):
    c = hub[0]
    assert (
        c.post(
            "/api/v1/login", json={"username": "admin", "password": "incorrect"}
        ).status_code
        == 401
    )
    from mcp import StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def bootstrap():
        target = "trial-" + uid()[:8]
        path = tmp_path / "trial-token"
        opts = StdioServerParameters(
            command=sys.executable,
            args=["control_mcp.py"],
            env={
                "FINDINGHUB_URL": url,
                "FINDINGHUB_USERNAME": "admin",
                "FINDINGHUB_PASSWORD": test_password,
                "FINDINGHUB_TARGET_USER": target,
                "FINDINGHUB_NEW_PASSWORD": uid(),
                "FINDINGHUB_TOKEN_FILE": str(path),
            },
        )
        async with stdio_client(opts) as (r, w), ClientSession(r, w) as session:
            await session.initialize()

            async def change(name, **kwargs):
                reply = await session.call_tool(
                    name, dict(**kwargs, idempotency_key=uid(), confirm=True)
                )
                assert not reply.isError, name
                return reply.structuredContent

            assert (await session.call_tool("identity", {})).structuredContent["admin"]
            await change("set_account", action="create_user", user=target)
            issued = await change("issue_token", scope="write", days=1)
            key = path.read_text()

            async def write(name, /, **a):
                return await remote(key, name, idempotency_key=uid(), **a)

            proj = await write("create_project", name="agent only")
            pid = proj["id"]
            await change(
                "set_member",
                project_id=pid,
                expected_version=proj["version"],
                user=target,
                role="contributor",
            )
            records = await write(
                "batch_create_findings",
                project_id=pid,
                items=[dict(content="fictional A"), dict(content="fictional B")],
            )
            ids = [item["id"] for item in records["items"]]
            batch = await write(
                "create_report",
                project_id=pid,
                name="trial",
                purpose="regular",
                finding_ids=ids,
            )
            await write(
                "update_report_items",
                project_id=pid,
                report_id=batch["id"],
                expected_version=batch["version"],
                items=[dict(finding_id=ids[0], status="drafted")],
            )
            report = await remote(
                key, "get_report", project_id=pid, report_id=batch["id"]
            )
            assert [item["status"] for item in report["items"]] == [
                "drafted",
                "planned",
            ]
            await change("revoke_token", token_id=issued["id"])
            await change("logout")
            assert (await session.call_tool("identity", {})).isError

    asyncio.run(bootstrap())


def test_dsh(hub):
    c, users, keys, web, pid, api = hub
    subprocess.run(
        ["node", "tests/clients/bridge.mjs"],
        check=True,
        timeout=30,
        env={
            "PATH": os.environ["PATH"],
            "SYSTEMROOT": os.getenv("SYSTEMROOT", ""),
            "HUB_URL": url + "/mcp",
            "FINDINGHUB_TOKEN": keys[0],
            "PROJECT_ID": pid,
        },
    )


def test_accounts(hub):
    c, users, keys, web, pid, api = hub

    def login(name, pw, code=200):
        r = c.post("/api/v1/login", json=dict(username=name, password=pw))
        assert r.status_code == code, r.status_code
        return r.json().get("token")

    admin = login("admin", test_password)

    def ctrl(key, op, code=200, **args):
        r = c.post("/api/v1/control/" + op, headers=headers(key), json=args)
        assert r.status_code == code, (op, r.status_code)
        return r.json()

    user = "member-" + uid()[:6]
    pw = uid()
    ctrl(admin, "create_user", user=user, password=pw)
    member = login(user, pw)
    ctrl(member, "users", 403)
    ctrl(web, "member", project_id=pid, user=user, role="reader")
    key = ctrl(member, "issue", scope="write")["token"]
    api("get_statistics", key)
    api("create_finding", key, 403, content="denied")
    ctrl(web, "member", project_id=pid, user=user, role="contributor")
    row = api("create_finding", key, content="member data")
    ctrl(web, "member", project_id=pid, user=user, role="remove")
    api("get_finding", key, 404, finding_id=row["id"])
    nextpw = uid()
    ctrl(member, "change_password", current_password=pw, password=nextpw)
    ctrl(member, "tokens", 401)
    login(user, pw, 401)
    member = login(user, nextpw)
    ctrl(admin, "disable", user=user)
    ctrl(member, "tokens", 401)
    login(user, nextpw, 401)
    ctrl(admin, "enable", user=user)
    ctrl(admin, "reset_password", user=user, password=pw)
    login(user, pw)


def test_batches(hub):
    c, users, keys, web, pid, api = hub
    x, y = [
        api("create_finding", content="schedule", retest_pending=True)["id"]
        for _ in range(2)
    ]
    items = [dict(finding_id=k, expected_version=1) for k in (x, y)]
    api("batch_manage_findings", action="claim", dry_run=True, items=items)
    api("batch_manage_findings", action="claim", items=items)
    api(
        "batch_manage_findings",
        action="archive",
        items=[dict(finding_id=x, expected_version=2), items[1]],
        code=409,
    )
    assert not api("get_finding", finding_id=x)["archived"]
    r = api("create_report", purpose="regular", name="test", finding_ids=[x, y])["id"]
    api("create_report", purpose="regular", name="conflict", finding_ids=[x], code=409)
    api(
        "update_report_items",
        report_id=r,
        expected_version=1,
        order=[y, x],
        items=[dict(finding_id=x, status="drafted")],
    )
    api(
        "update_report_items",
        report_id=r,
        expected_version=2,
        items=[dict(finding_id=x, status="planned")],
        code=409,
    )
    api(
        "update_report_items",
        report_id=r,
        expected_version=2,
        items=[dict(finding_id=x, status="planned")],
        reason="more evidence",
    )
    assert api("get_report", report_id=r)["items"][0]["finding_id"] == y
    api("update_report_status", report_id=r, expected_version=3, status="cancelled")
    api("create_report", purpose="regular", name="again", finding_ids=[x])
    api(
        "add_retest",
        finding_id=x,
        expected_version=2,
        conclusion="partial",
        retest_pending=True,
    )
    api("add_retest", finding_id=x, expected_version=3, conclusion="complete")
    assert len(api("list_retests", finding_id=x)["items"]) == 2
    assert api("search_findings", queue="retest", keyword="schedule")["total"] == 1
    assert any(
        e["result"] == "invalid_transition" for e in api("get_activity")["items"]
    )


def test_web_team(hub, tmp_path):
    from playwright.sync_api import sync_playwright

    c, users, keys, web, pid, api = hub
    username = "editor" + uid()[:4]
    pw = uid()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            channel="chrome"
            if sys.platform == "win32" or shutil.which("google-chrome")
            else None
        )

        def login(name, password):
            page = browser.new_page(viewport={"width": 1440, "height": 940})
            page.set_default_timeout(5500)
            page.goto(url)
            if os.getenv("QA_SCREENSHOT"):
                page.screenshot(path="data/login.png")
            page.get_by_placeholder("账号", exact=True).fill(name)
            page.get_by_placeholder("平台密码").fill(password)
            page.get_by_role("button", name="登录", exact=True).click()
            page.locator("nav").wait_for()
            return page

        page = login("admin", test_password)
        page.locator("aside .addProject").click()
        name = "研发中心" + uid()[:4]
        page.get_by_placeholder("项目名称").fill(name)
        page.get_by_text("创建项目", exact=True).click()
        page.get_by_text("登记漏洞").wait_for()
        page.locator("nav button").last.click()
        page.get_by_role("tab", name="用户管理").click()
        page.get_by_text("新建用户", exact=True).first.click()
        page.get_by_placeholder("用户账号").fill(username)
        page.get_by_placeholder("新密码，至少 8 位").fill(pw)
        page.get_by_text("保存账号").click()
        page.get_by_text(username, exact=True).first.wait_for()
        page.get_by_role("tab", name="项目成员").click()
        page.locator(".team .el-select__input:visible").first.click()
        page.locator(".el-select-dropdown__item").filter(has_text=username).last.click()
        page.get_by_text("添加成员").click()
        page.locator(".person").filter(has_text=username).first.wait_for()
        second = login(username, pw)
        second.get_by_role("button", name="登记漏洞").click()
        second.get_by_placeholder("标题（可选）").fill("订单资料复核")
        second.get_by_placeholder("只提交已选片段").fill("example")
        second.get_by_text("保存记录").click()
        second.get_by_text("订单资料复核", exact=True).first.wait_for()
        page.locator("nav button").first.click()
        page.get_by_text("订单资料复核", exact=True).first.wait_for()
        page.locator(".el-table").get_by_text("未安排", exact=True).first.wait_for()
        page.locator("section button").first.click()
        page.get_by_text("订单资料复核", exact=True).first.wait_for()
        page.reload()
        page.get_by_text("订单资料复核", exact=True).first.wait_for()
        if os.getenv("QA_SCREENSHOT"):
            page.screenshot(path="data/dashboard.png")
        page.get_by_text("我的视图", exact=True).first.click()
        page.get_by_placeholder("视图名称").fill("本次核对")
        page.get_by_text("保存视图", exact=True).click()
        page.locator(".person").filter(has_text="本次核对").wait_for()
        page.reload()
        page.get_by_text("我的视图", exact=True).first.click()
        page.locator(".person").filter(has_text="本次核对").wait_for()
        browser.close()


def test_markdown_refs_and_versions(hub):
    c, users, keys, web, pid, api = hub
    body = (
        "![image][screenshot] ![](./folder/a%20b.png) ![](https://example.invalid/ext.png) "
        + chr(96)
        + "![](ignore.jpg)"
        + chr(96)
        + '\n\n[screenshot]: <./目录/图 1.png> "title"'
    )
    first = api("create_finding", content=body, missing=["manual.png"])
    assert first["missing"] == ["folder/a b.png", "manual.png", "目录/图 1.png"]
    updated = api(
        "update_finding", finding_id=first["id"], expected_version=1, content="changed"
    )
    assert updated["missing"] == ["manual.png"]
    restored = api(
        "restore_revision", finding_id=first["id"], revision=1, expected_version=2
    )
    assert restored["version"] == 3 and restored["missing"] == first["missing"]
    result = api(
        "update_finding", finding_id=first["id"], content="latest", expected_version=3
    )
    assert result["missing"] == ["manual.png"]
    assert (
        api("get_finding", finding_id=first["id"])["discoveries"][0]["content"] == body
    )

    from backend.service import finding

    legacy = api("get_finding", finding_id=first["id"])
    legacy["revisions"][0].pop("manual_missing")
    finding(
        {"findings": {first["id"]: legacy}, "files": {}},
        "restore_revision",
        dict(finding_id=first["id"], expected_version=4, revision=1),
        users[0],
        True,
    )
    assert legacy["manual_missing"] == ["manual.png"]


def test_merge_preview_conflict(hub):
    c, users, keys, web, pid, api = hub
    x, y = [api("create_finding", content="merge preview")["id"] for _ in range(2)]
    args = dict(
        finding_id=x,
        expected_version=1,
        target_id=y,
        expected_target_version=1,
        reason="duplicate",
    )
    preview = api("merge_findings", dry_run=True, **args)
    assert preview["target_version"] == 1
    api("update_finding", finding_id=y, expected_version=1, content="new material")
    api("merge_findings", confirm=True, code=409, **args)
    assert not api("get_finding", finding_id=x)["merged_into"]


def test_private_views(hub):
    c, users, keys, web, pid, api = hub
    filters = dict(period="month", queue="incomplete", keyword="核实附件")
    view = api("save_view", name="本月缺件", filters=filters)
    assert not api("list_views", keys[1])["items"]
    api("delete_view", keys[1], 404, view_id=view["id"], expected_version=1)
    api(
        "save_view",
        code=400,
        name="冲突",
        filters={**filters, "start": "2025-01-01T00:00:00Z"},
    )
    api("save_view", code=409, name="本月缺件", filters={})
    assert api("search_findings", **filters)["total"] == 0
    record = api("create_finding", title="核实附件", content="![](local.png)")
    result = asyncio.run(remote(keys[0], "list_views", project_id=pid))["items"][0]
    assert result["filters"] == filters
    found = api("search_findings", **result["filters"])
    assert found["start"] < found["end"] and found["timezone"]
    assert (
        found["items"][0]["id"] == record["id"]
        and found["items"][0]["missing_count"] == 1
    )
    args = dict(view_id=view["id"], expected_version=1)
    assert (
        api(
            "save_view", **args, name="本周缺件", filters={**filters, "period": "week"}
        )["version"]
        == 2
    )
    api("delete_view", code=409, **args)
    api("delete_view", view_id=view["id"], expected_version=2)
    assert not api("list_views")["items"]


def test_duplicate_review(hub):
    c, users, keys, web, pid, api = hub
    data = dict(
        title="订单核对",
        content="虚构原文 " + uid(),
        tags=["订单核对"],
        source_ref=uid(),
    )
    x, y = [api("create_finding", k, **data)["id"] for k in keys[:2]]
    z = api("create_finding", content="other", tags=data["tags"])["id"]
    result = asyncio.run(
        remote(keys[0], "find_duplicates", project_id=pid, finding_id=x)
    )
    assert result["items"][0]["id"] == y and len(result["items"][0]["reasons"]) == 4
    assert result["items"][1]["id"] == z
    api("find_duplicates", keys[2], 404, finding_id=x)
    args = dict(
        finding_id=x,
        target_id=y,
        expected_version=1,
        expected_target_version=1,
        reason="对照",
    )
    before = api("get_statistics")["duplicate"]
    api("link_findings", keys[1], relation="possible", **args)
    assert api("get_statistics")["duplicate"] == before + 1
    assert api("get_finding", finding_id=x)["pending_duplicates"][0]["target_id"] == y
    assert api("search_findings", queue="duplicate")["total"] == before + 1
    api(
        "link_findings",
        finding_id=y,
        target_id=x,
        expected_version=1,
        expected_target_version=2,
        relation="independent",
        reason="不同范围",
    )
    assert api("get_statistics")["duplicate"] == before
    reviewed = api("get_finding", finding_id=x)
    assert not reviewed["pending_duplicates"]
    assert reviewed["current_relations"][0]["relation"] == "independent"
    assert y not in [r["id"] for r in api("find_duplicates", finding_id=x)["items"]]
    api("archive_finding", finding_id=z, expected_version=1)
    api(
        "merge_findings",
        code=409,
        finding_id=x,
        target_id=z,
        expected_version=2,
        reason="test",
        confirm=True,
    )


def test_report_rounds(hub):
    c, users, keys, web, pid, api = hub
    f = api("create_finding", content="round test")["id"]
    r = api("create_report", finding_ids=[f], name="first", purpose="regular")["id"]
    api(
        "update_report_items",
        report_id=r,
        expected_version=1,
        items=[dict(finding_id=f, status=st) for st in ("drafted", "reviewed")],
        code=400,
    )
    for i, st in enumerate(("drafted", "reviewed", "delivered"), 1):
        api(
            "update_report_status",
            report_id=r,
            expected_version=i,
            status=st,
            confirm=True,
        )
    new = api(
        "create_report", finding_ids=[f], name="next", purpose="regular", round=2
    )["id"]
    api("update_report_status", report_id=new, expected_version=1, status="drafted")
    assert api("search_findings", keyword="round test", queue="review")["total"] == 1
    assert api("search_findings", report_id=r, report_status="delivered")["total"] == 1
    api(
        "update_report_status",
        report_id=new,
        expected_version=2,
        status="planned",
        reason="   ",
        code=409,
    )
    api("update_report_status", report_id=new, expected_version=2, status="cancelled")
    assert (
        api("search_findings", keyword="round test", report_status="delivered")["total"]
        == 1
    )
    batch = api(
        "batch_create_findings",
        items=[dict(content="utc", deadline="2026-12-24T01:00:00+08:00")],
    )
    assert (
        api("get_finding", finding_id=batch["items"][0]["id"])["deadline"]
        == "2026-12-23T17:00:00+00:00"
    )


def test_control_agent(hub, tmp_path):
    from mcp import StdioServerParameters
    from mcp.client.stdio import stdio_client

    c, users, keys, web, pid, api = hub
    path = tmp_path / "new-token"

    async def run(token, allowed):
        opts = StdioServerParameters(
            command=sys.executable,
            args=["control_mcp.py"],
            env={
                "FINDINGHUB_WEB_TOKEN": token,
                "FINDINGHUB_URL": url,
                "FINDINGHUB_TOKEN_FILE": str(path),
            },
        )
        async with stdio_client(opts) as (r, w), ClientSession(r, w) as session:
            await session.initialize()
            assert len((await session.list_tools()).tools) == 10

            async def call(name, fail=False, **kw):
                reply = await session.call_tool(name, kw)
                assert bool(reply.isError) == fail, name
                return reply.structuredContent

            if not allowed:
                await call("list_tokens", True)
                return
            assert (await call("identity"))["user"] == users[0]
            await call("list_users", True)
            project = await call("project_members", project_id=pid)
            args = dict(
                project_id=pid,
                user=users[2],
                role="reader",
                expected_version=project["version"],
                idempotency_key=uid(),
            )
            await call("set_member", True, **args)
            await call("set_member", **args, confirm=True)
            assert api("get_project", keys[2])["members"][users[2]] == "reader"
            await call(
                "set_member", True, **{**args, "idempotency_key": uid()}, confirm=True
            )
            await call(
                "set_member",
                **{
                    **args,
                    "idempotency_key": uid(),
                    "expected_version": project["version"] + 1,
                    "role": "remove",
                },
                confirm=True,
            )
            result = await call(
                "issue_token", scope="read", days=1, idempotency_key=uid(), confirm=True
            )
            assert "token" not in result
            key = path.read_text()
            api("get_statistics", key)
            await call(
                "issue_token",
                True,
                scope="read",
                days=1,
                idempotency_key=uid(),
                confirm=True,
            )
            assert key == path.read_text()
            await call(
                "revoke_token",
                token_id=result["id"],
                idempotency_key=uid(),
                confirm=True,
            )
            api("get_statistics", key, 401)

    asyncio.run(run(web, True))
    asyncio.run(run(keys[0], False))
