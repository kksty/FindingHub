import os, shutil, asyncio, subprocess, sys, time, io, zipfile
from concurrent.futures import ThreadPoolExecutor
import pytest, httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from backend.db import engine, Session, User, uid, digest
from backend.catalog import catalog

url = "http://127.0.0.1:18765"


def headers(k):
    return {"Cookie": "hub=" + k}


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
        # This isolated test process handles the whole suite from a single IP.
        env={
            **os.environ,
            "ADMIN_PASSWORD": test_password,
            "LOGIN_LIMIT": "100",
            "RATE_LIMIT": "1800",
        },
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
                from backend.main import reset

                users = ["admin", uid(), uid()]
                for u in users[1:]:
                    s.add(User(id=u, name=u))
                    reset(s, u, test_password)
            keys = [
                c.post(
                    "/api/v1/login", json=dict(username=u, password=test_password)
                ).cookies["hub"]
                for u in users
            ]
            web = keys[0]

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
                json=dict(project_id=pid, user=users[1], role="member"),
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
    inspection = api("check_evidence", report_id=rid)
    assert inspection["ready"] and inspection["items"][0]["version"] == 2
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
    assert (
        api("search_findings", keyword="插图/示例 1.png", full_text=True)["total"] == 5
    )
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
    for i, st in enumerate(["drafted", "delivered"], 1):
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
    assert api("get_report", report_id=rid)["version"] == 3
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


def test_shared_notes(hub):
    _, users, keys, _, pid, api = hub
    first = api("create_finding", content="note fixture one")
    second = api("create_finding", content="note fixture two", note="已有")
    item = dict(
        finding_id=first["id"],
        expected_version=1,
        expected_note_version=0,
        note=" 本月暂缓 ",
    )
    stale = dict(item, finding_id=second["id"])
    api("batch_set_finding_notes", code=409, items=[item, stale])
    assert api("get_finding", finding_id=first["id"])["note"] == ""
    result = api(
        "batch_set_finding_notes", items=[item, dict(stale, expected_note_version=1)]
    )
    assert result["items"][1]["note_version"] == 2
    for extended in (True, False):
        rows = api("search_findings", keys[1], full_text=extended)["items"]
        row = next(x for x in rows if x["id"] == first["id"])
        assert row["note"] == "本月暂缓" and row["note_version"] == 1 and row["note_at"]
    api("set_finding_note", keys[1], code=409, **item)
    out = asyncio.run(
        remote(
            keys[1],
            "set_finding_note",
            project_id=pid,
            idempotency_key=uid(),
            **dict(item, expected_note_version=1, note=""),
        )
    )
    assert out["version"] == 1 and out["note_version"] == 2 and not out["note"]
    detail = api("get_finding", finding_id=first["id"])
    assert len(detail["revisions"]) == 1 and detail["note_version"] == 2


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
            args=["--host-resolver-rules=MAP hub.test 127.0.0.1", "--no-proxy-server"],
            channel="chrome"
            if sys.platform == "win32" or shutil.which("google-chrome")
            else None,
        )
        page = browser.new_page(timezone_id="America/Los_Angeles")
        page.set_default_timeout(4000)
        page.on("pageerror", lambda e: print(e))
        http_url = url.replace("127.0.0.1", "hub.test")
        page.goto(http_url)
        page.locator(".art .orbit .core svg").wait_for()
        assert page.locator(".art .orbit span svg").count() == 4
        icon = page.locator('link[rel="icon"]').evaluate("link => link.href")
        assert page.evaluate(
            """async url => {
                const image = new Image();
                image.src = url;
                await image.decode();
                return image.naturalWidth > 0;
            }""",
            icon,
        )
        assert not page.evaluate("window.isSecureContext")
        page.get_by_placeholder("账号", exact=True).fill("admin")
        page.get_by_placeholder("平台密码").fill(test_password)
        page.get_by_role("button", name="登录", exact=True).click()
        page.get_by_text("跨入口更新", exact=True).first.wait_for()
        page.get_by_label(cross["number"], exact=True).check()
        page.get_by_role("button", name="更多操作", exact=True).click()
        page.get_by_role("button", name="预览资料清单").click()
        import json

        raw = page.get_by_label("资料清单", exact=True).input_value()
        handoff = json.loads(raw)
        assert "跨入口更新" not in raw and web not in raw
        assert handoff["arguments"]["expected_versions"] == {cross["id"]: 2}
        page.keyboard.press("Escape")
        page.get_by_role("button", name="清除选择").click()
        assert not page.get_by_label(cross["number"], exact=True).is_checked()
        page.get_by_role("button", name="登记漏洞").click()
        page.get_by_placeholder("标题（可选）").fill("虚构资料")
        page.locator(".folder-extra summary").click()
        page.get_by_placeholder("选择或输入路径").fill("资料 / 示例")
        page.get_by_placeholder("只提交已选片段").fill("<script>example</script>")
        page.get_by_placeholder("团队备注（可选").fill("暂缓处理")
        page.get_by_text("来源、通报与复测（可选）").click()
        page.get_by_label("通报截止时间", exact=True).fill("2027-01-01T00:15:00")
        page.get_by_text("来源、通报与复测（可选）").click()
        directory = tmp_path / "figures"
        directory.mkdir()
        (directory / "demo 1.txt").write_bytes(b"example fixture")
        page.locator("input[webkitdirectory]").set_input_files(str(directory))
        page.get_by_label("附件相对路径").wait_for()
        assert page.get_by_label("附件相对路径").input_value() == "figures/demo 1.txt"
        page.get_by_text("保存记录").click()
        page.get_by_text("虚构资料").first.click()
        page.get_by_text("<script>example</script>", exact=True).first.wait_for()
        page.get_by_text("通报记录（可选）", exact=True).click()
        page.get_by_text("2027-01-01 00:15:00（Asia/Shanghai）").wait_for()
        page.get_by_text("通报记录（可选）", exact=True).click()
        page.get_by_text("暂缓处理", exact=True).wait_for()
        page.get_by_role("button", name="编辑备注", exact=True).click()
        page.get_by_placeholder("例如：12 月同一 IP").fill("下月再考虑")
        page.get_by_role("button", name="保存备注").click()
        page.get_by_text("下月再考虑", exact=True).wait_for()
        row = api("search_findings", keyword="虚构资料")["items"][0]
        assert row["note"] == "下月再考虑"
        assert (
            api("get_finding", finding_id=row["id"])["deadline"]
            == "2026-12-31T16:15:00+00:00"
        )
        with page.expect_response("**/findings/get_activity"):
            page.get_by_text("操作时间线", exact=False).first.click()
        page.locator(".history-sections .person").filter(
            has_text="查看详情"
        ).first.wait_for()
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
        assert info["folder"] == "资料/示例"
        page.get_by_text("虚构资料", exact=True).first.click()
        page.get_by_role("button", name="编辑", exact=True).click()
        remove = page.get_by_role("button", name="移除已有附件")
        remove.click()
        page.get_by_role("button", name="撤销移除").click()
        remove.click()
        (directory / "demo 1.txt").write_bytes(b"replacement")
        page.locator("input[webkitdirectory]").set_input_files(str(directory))
        page.get_by_label("附件相对路径").wait_for()
        page.get_by_text("保存记录").click()
        page.locator(".el-drawer").wait_for(state="hidden")
        updated = api("get_finding", finding_id=selected["id"])
        assert len(updated["attachment_ids"]) == 1
        assert updated["attachment_ids"] != info["attachment_ids"]
        assert updated["attachments"][0]["path"] == "figures/demo 1.txt"
        api(
            "restore_revision",
            finding_id=selected["id"],
            expected_version=updated["version"],
            revision=info["version"],
        )
        restored = api("get_finding", finding_id=selected["id"])
        assert restored["attachments"] == info["attachments"]
        page.get_by_text("虚构资料", exact=True).first.click()
        page.locator(".detail-actions").get_by_text("更多操作").click()
        page.get_by_role("menuitem", name="复测").click()
        submit = page.get_by_role("button", name="登记复测")
        assert submit.is_disabled()
        conclusion = page.get_by_placeholder("复测结论")
        conclusion.fill("示例复测通过")
        page.route("**/findings/add_retest", lambda route: route.abort(), times=1)
        submit.click()
        page.locator(".el-message--error").first.wait_for()
        assert conclusion.input_value() == "示例复测通过"
        submit.click()
        page.locator(".el-drawer").wait_for(state="hidden")
        assert (
            api("get_finding", finding_id=selected["id"])["retests"][-1]["conclusion"]
            == "示例复测通过"
        )
        page.get_by_title("查看文件夹 · 资料/示例").first.click()
        page.get_by_text("跨入口更新", exact=True).first.wait_for(state="hidden")
        page.get_by_role("button", name="登记漏洞").click()
        assert page.get_by_placeholder("选择或输入路径").input_value() == "资料/示例"
        page.get_by_placeholder("标题（可选）").fill("纯标题示例")

        def lose_response(route):
            request = route.request
            # hub.test is mapped only inside Chrome, not Playwright's HTTP client.
            response = c.post(
                "/api/v1/findings/create_finding",
                json=request.post_data_json,
                headers={"cookie": request.all_headers()["cookie"], "X-Client": "web"},
            )
            route.abort()
            assert response.status_code == 200

        page.route("**/findings/create_finding", lose_response, times=1)
        with page.expect_event(
            "requestfailed", predicate=lambda r: r.url.endswith("/create_finding")
        ):
            page.get_by_text("保存记录").click()
        page.get_by_text("保存记录").click()
        page.get_by_text("纯标题示例", exact=True).first.wait_for()
        created = api("search_findings", keyword="纯标题示例")
        assert created["total"] == 1
        assert created["items"][0]["folder"] == "资料/示例"
        fid = created["items"][0]["id"]
        rid = api(
            "create_report", name="纯标题批次", purpose="summary", finding_ids=[fid]
        )["id"]
        api("update_finding", finding_id=fid, expected_version=1, content="补充说明")
        page.locator("nav button").nth(3).click()
        page.get_by_placeholder("报告名称或负责人").fill("纯标题批次")
        row = page.locator(".batch-row").filter(has_text="纯标题批次")
        row.get_by_text("未写 1", exact=False).wait_for()
        row.get_by_role("button", name="查看", exact=True).click()
        page.get_by_text("库存已到 v2").wait_for()
        deliver = page.get_by_role("button", name="标记为已交付")
        assert deliver.is_disabled()
        page.on("dialog", lambda d: d.accept())
        page.get_by_role("button", name="刷新版本").click()
        page.get_by_text("库存已到 v2").wait_for(state="hidden")
        page.get_by_role("button", name="标记为已写", exact=True).click()
        deliver.click()
        row.get_by_text("全部已交付").wait_for()
        assert api("get_report", report_id=rid)["items"][0]["revision"] == 2
        page.keyboard.press("Escape")
        page.locator(".el-dialog:visible").wait_for(state="hidden")
        page.locator("nav button").nth(1).click()
        current = page.locator(".records .record").filter(has_text="纯标题示例")
        current.get_by_role("button", name="领取", exact=True).click()
        current.get_by_text("已领取", exact=True).wait_for()
        current.locator('input[type="checkbox"]').check()
        page.get_by_role("button", name="登记报告已写完", exact=True).click()
        page.get_by_placeholder("报告成品名称").fill("本地成品")
        page.get_by_role("button", name="确认登记已写报告").click()
        current.get_by_text("已写", exact=True).wait_for()
        work = api("create_finding", title="团队交接演示")
        direct = api("create_finding", title="直接分配演示")
        page.reload()
        page.get_by_label(direct["number"], exact=True).check()
        page.get_by_role("button", name="分配给成员", exact=True).click()
        page.get_by_role("combobox", name="选择接手人").click()
        page.get_by_role("option").filter(has_text=users[1]).click()
        page.get_by_placeholder("转交理由、当前进度").fill("整理第一版")
        page.get_by_role("button", name="确认分配给成员").click()
        page.locator(".records .record").filter(has_text=direct["number"]).get_by_text(
            users[1]
        ).wait_for()
        assigned = api("get_finding", keys[1], finding_id=direct["id"])
        assert (
            assigned["version"] == 2
            and assigned["handoff"]["previous_assignee"] is None
        )
        assert (
            api("search_findings", keys[1], queue="incoming", keyword="直接分配演示")[
                "total"
            ]
            == 1
        )
        page.get_by_label(work["number"], exact=True).check()
        page.get_by_role("button", name="领取并生成 Agent 清单").click()
        manifest = json.loads(page.get_by_label("资料清单", exact=True).input_value())
        assert manifest["arguments"]["expected_versions"] == {work["id"]: 2}
        assert manifest["items"][0]["revision"] == 2
        page.keyboard.press("Escape")
        page.locator(".el-dialog:visible").wait_for(state="hidden")
        page.get_by_label(work["number"], exact=True).check()
        page.get_by_role("button", name="转交给成员", exact=True).click()
        page.get_by_role("combobox", name="选择接手人").click()
        page.get_by_role("option").filter(has_text=users[1]).click()
        page.get_by_placeholder("转交理由、当前进度").fill("请继续整理")
        page.get_by_role("button", name="确认转交给成员").click()
        page.locator(".records .record").filter(has_text=work["number"]).get_by_text(
            users[1]
        ).wait_for()
        api(
            "assign_finding",
            keys[1],
            finding_id=work["id"],
            expected_version=3,
            assignee="admin",
            reason="请确认图表",
        )
        page.get_by_role("button", name="转交给我的未写项").click()
        page.locator(".transfer-summary").filter(has_text="请确认图表").wait_for()
        page.get_by_text("团队交接演示", exact=True).click()
        page.locator(".handoff-note").get_by_text("请确认图表").wait_for()
        page.keyboard.press("Escape")
        page.locator(".el-drawer").wait_for(state="hidden")
        page.locator("nav button").nth(1).click()
        records = [api("create_finding", title=f"分页示例{i:02}") for i in range(21)]
        query = page.get_by_placeholder("搜索编号、标题或正文")
        query.fill("分页示例")
        query.press("Enter")
        page.get_by_text("分页示例20", exact=True).wait_for()
        page.get_by_role("button", name="下一页").click()
        page.get_by_text("分页示例00", exact=True).wait_for()
        summary = page.locator(".page-summary")
        summary.get_by_text("第 2 / 2 页").wait_for()
        size = page.get_by_label("每页显示条数")
        size.select_option("10")
        summary.get_by_text("第 1 / 3 页").wait_for()
        assert page.locator(".record:not(.headings)").count() == 10
        page.locator(".el-pager").get_by_text("3", exact=True).click()
        summary.get_by_text("第 3 / 3 页").wait_for()
        assert page.locator(".record:not(.headings)").count() == 1
        page.set_viewport_size({"width": 375, "height": 800})
        assert page.locator(".pager").evaluate("el => el.scrollWidth <= el.clientWidth")
        page.set_viewport_size({"width": 1280, "height": 720})
        size.select_option("20")
        summary.get_by_text("第 1 / 2 页").wait_for()
        page.get_by_role("button", name="下一页").click()
        summary.get_by_text("第 2 / 2 页").wait_for()
        query.fill("分页示例20")
        page.get_by_role("button", name="上一页").click()
        page.get_by_text("分页示例20", exact=True).wait_for()
        assert page.get_by_role("button", name="下一页").is_disabled()
        query.fill("分页示例")
        query.press("Enter")
        page.get_by_text("分页示例19", exact=True).wait_for()
        query.fill("分页示例00")
        page.get_by_role("button", name="下一页").click()
        page.get_by_text("分页示例00", exact=True).wait_for()
        assert page.get_by_role("button", name="上一页").is_disabled()
        query.fill("分页示例")
        query.press("Enter")
        page.get_by_label(records[20]["number"], exact=True).check()
        page.get_by_role("button", name="下一页").click()
        page.get_by_label(records[0]["number"], exact=True).check()
        page.get_by_text("其他页 1 条", exact=False).wait_for()
        page.get_by_role("button", name="更多操作", exact=True).click()
        page.get_by_role("button", name="新建批次").click()
        page.get_by_placeholder("批次名称", exact=True).fill("跨页组批")
        page.get_by_role("button", name="确认组批").click()
        page.locator(".batch-row").filter(has_text="跨页组批").wait_for()
        browser.close()
    api("update_finding", finding_id=records[0]["id"], expected_version=1, title="新版")
    batches = asyncio.run(remote(keys[1], "list_reports", project_id=pid))["items"]
    batch = next(r for r in batches if r["name"] == "跨页组批")
    assert batch["counts"]["planned"] == 2
    report = asyncio.run(
        remote(keys[1], "get_report", project_id=pid, report_id=batch["id"])
    )
    items = {i["finding_id"]: i for i in report["items"]}
    assert set(items) == {records[0]["id"], records[20]["id"]}
    pinned = items[records[0]["id"]]
    assert pinned["revision"] == 1 and pinned["current_version"] == 2
    assert pinned["data"]["title"] == "分页示例00"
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
    assert (
        c.post(
            "/api/v1/control/issue", headers=headers(web), json={"scope": "read"}
        ).status_code
        == 404
    )
    assert (
        c.post(
            "/api/v1/findings/get_context",
            headers={"Authorization": "Bearer " + web},
            json={},
        ).status_code
        == 401
    )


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

        opts = StdioServerParameters(
            command=sys.executable,
            args=["control_mcp.py"],
            env={
                "FINDINGHUB_URL": url,
                "FINDINGHUB_USERNAME": "admin",
                "FINDINGHUB_PASSWORD": test_password,
                "FINDINGHUB_TARGET_USER": target,
                "FINDINGHUB_NEW_PASSWORD": uid(),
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
            key = hub[3]

            async def write(name, /, **a):
                return await remote(key, name, idempotency_key=uid(), **a)

            proj = await write("create_project", name="agent only")
            pid = proj["id"]
            await change(
                "set_member",
                project_id=pid,
                expected_version=proj["version"],
                user=target,
                role="member",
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
            "FINDINGHUB_USERNAME": "admin",
            "FINDINGHUB_PASSWORD": test_password,
            "PROJECT_ID": pid,
        },
    )


def test_accounts(hub):
    c, users, keys, web, pid, api = hub

    def login(name, pw, code=200):
        r = c.post("/api/v1/login", json=dict(username=name, password=pw))
        assert r.status_code == code, r.status_code
        return r.cookies.get("hub")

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
    ctrl(member, "backup_status", 403)
    assert "平台管理员" not in ctrl(admin, "backup_status")["default_credentials"]
    ctrl(
        admin,
        "backup_settings",
        400,
        folder="../oops",
        days=1,
        keep_count=1,
        enabled=True,
    )
    assert (
        ctrl(
            admin, "backup_settings", folder="daily", days=7, keep_count=1, enabled=True
        )["days"]
        == 7
    )
    ctrl(admin, "grant_admin", user=user)
    ctrl(member, "users", 401)
    member = login(user, pw)
    ctrl(member, "users")
    assert "default_credentials" not in ctrl(member, "backup_status")
    ctrl(member, "disable", 403, user="admin")
    ctrl(member, "grant_admin", 403, user=users[1])
    api("get_project", member)
    ctrl(admin, "revoke_admin", user=user)
    member = login(user, pw)
    ctrl(member, "users", 403)
    ctrl(member, "member", 404, project_id=pid, user=user, role="member")
    ctrl(web, "member", project_id=pid, user=user, role="member")
    key = member
    api("get_statistics", key)
    row = api("create_finding", key, content="member data")
    ctrl(web, "member", project_id=pid, user=user, role="remove")
    api("get_finding", key, 404, finding_id=row["id"])
    nextpw = uid()
    ctrl(member, "change_password", current_password=pw, password=nextpw)
    ctrl(member, "users", 401)
    login(user, pw, 401)
    member = login(user, nextpw)
    ctrl(admin, "disable", user=user)
    ctrl(member, "users", 401)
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
            page.get_by_role("navigation", name="项目工作空间").wait_for()
            return page

        page = login("admin", test_password)
        page.locator("aside .addProject").click()
        name = "研发中心" + uid()[:4]
        page.get_by_placeholder("项目名称").fill(name)
        page.get_by_text("创建项目", exact=True).click()
        page.get_by_role("button", name="登记漏洞", exact=True).wait_for()
        page.get_by_role("button", name="到漏洞池查看每一步").click()
        page.locator(".walkthrough").wait_for()
        page.get_by_role("button", name="新手指南").click()
        page.locator(".stages .writing").click()
        page.locator(".no-results").wait_for()
        page.locator("nav button").last.click()
        page.get_by_role("tab", name="自动备份").click()
        page.get_by_text("启用定期备份").wait_for()
        page.get_by_role("button", name="保存计划").click()
        page.get_by_text("已保存备份计划").wait_for()
        assert not page.get_by_role("tab", name="项目成员").count()
        assert not page.locator("aside .el-select").count()
        page.get_by_text("全平台备份", exact=True).wait_for()
        page.get_by_role("tab", name="自动备份").press("ArrowDown")
        page.get_by_role("heading", name="我的账号", exact=True).wait_for()
        page.set_viewport_size({"width": 375, "height": 812})
        page.get_by_role("tab", name="用户管理").click()
        page.get_by_placeholder("搜索账号或名称").fill("no-such-" + uid())
        page.get_by_text("没有匹配的账号").wait_for()
        page.get_by_placeholder("搜索账号或名称").fill("")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.set_viewport_size({"width": 1440, "height": 940})
        page.get_by_text("新建用户", exact=True).first.click()
        page.get_by_placeholder("用户账号").fill(username)
        page.get_by_placeholder("新密码，至少 8 位").fill(pw)
        page.get_by_text("保存账号").click()
        page.get_by_text(username, exact=True).first.wait_for()
        page.get_by_role("button", name="返回工作空间").click()
        page.get_by_role("button", name="项目设置").click()
        assert not page.get_by_role("tab", name="自动备份").count()
        page.get_by_role("button", name="设为默认项目").click()
        page.get_by_role("button", name="已设为默认项目").wait_for()
        page.get_by_role("tab", name="项目时区").click()
        page.get_by_text("中国标准时间", exact=False).first.wait_for()
        page.get_by_role("tab", name="项目管理").click()
        page.get_by_label("字段约定", exact=True).fill("按资料来源分类")
        page.get_by_role("button", name="保存约定").click()
        page.get_by_text("字段约定已更新").wait_for()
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
        second.get_by_role("button", name="筛选").first.click()
        second.get_by_placeholder("词一，词二").first.fill("订单资料复核，example")
        second.get_by_role("button", name="搜索全部可见项目").click()
        second.locator(".global-result").filter(has_text="订单资料复核").click()
        second.get_by_role("button", name="对比其他记录").wait_for()
        page.locator("nav button").first.click()
        page.get_by_text("订单资料复核", exact=True).first.wait_for()
        page.locator(".records").get_by_text("待领取", exact=True).first.wait_for()
        record = page.locator(".records .record").filter(has_text="订单资料复核")
        record.get_by_role("button", name="领取", exact=True).click()
        record.get_by_text("已领取", exact=True).wait_for()
        record.locator('input[type="checkbox"]').check()
        page.get_by_role("button", name="转交给成员", exact=True).click()
        page.locator(".el-dialog:visible .el-select__input").click()
        page.locator(".el-select-dropdown__item:visible").filter(
            has_text=username
        ).last.click()
        page.get_by_placeholder("转交理由").fill("同事继续写")
        page.get_by_role("button", name="确认转交给成员").click()
        record.get_by_text(username, exact=True).wait_for()
        record.locator('input[type="checkbox"]').check()
        page.get_by_role("button", name="回收至漏洞池").click()
        page.get_by_placeholder("归还理由", exact=False).fill("调整安排")
        page.get_by_role("button", name="确认归还或回收").click()
        record.get_by_text("待领取", exact=True).wait_for()
        page.get_by_role("button", name="批量导入").click()
        page.locator(".el-drawer textarea").first.fill(
            '[{"title":"订单资料复核","content":"same title"},{"content":"![a](missing.png)"}]'
        )
        page.get_by_placeholder("导入来源", exact=False).fill("WebQA")
        page.get_by_role("button", name="预览入库").click()
        page.get_by_text("新增 1 · 疑似重复 1 · 缺少附件 1").wait_for()
        page.get_by_role("button", name="导入所选 1 条").click()
        page.get_by_text("WebQA · 逐行结果").wait_for()
        page.keyboard.press("Escape")
        page.locator(".el-drawer").last.wait_for(state="hidden")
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


def test_attachment_path_conflicts():
    from backend.service import Error, check_attachment_paths

    check_attachment_paths([f"images/group/{i}.png" for i in range(500)])
    check_attachment_paths(["a", "ab/c", "ab/d"])
    for paths in (
        ["a", "A/test/b"],
        ["A/test/b", "a"],
        ["café.png", "cafe\u0301.PNG"],
        ["dir/a", "dir/a"],
    ):
        with pytest.raises(Error) as error:
            check_attachment_paths(paths)
        assert error.value.body["code"] == "path_collision"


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


def test_search_range(hub):
    *_, api = hub
    for end in ("2025-01-01T00:00:00Z", "2024-12-31T23:59:59Z"):
        filters = dict(start="2025-01-01T08:00:00+08:00", end=end)
        assert api("search_findings", code=400, **filters)["code"] == "invalid_range"
        result = api("save_view", code=400, name="时间筛选", filters=filters)
        assert result["code"] == "invalid_range"
    assert not api("list_views")["items"]
    api("search_findings", start=filters["start"], end="2025-01-01T00:00:01Z")


def test_tag_search(hub):
    *_, api = hub
    api("create_finding", title="示例", tags=["甲", " 乙 "])
    assert api("search_findings", tags=[" 甲", "乙", " "])["total"] == 1
    assert api("search_findings", tags=["甲", "丙"])["total"] == 0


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
        items=[dict(finding_id=f, status=st) for st in ("drafted", "delivered")],
        code=400,
    )
    for i, st in enumerate(("drafted", "delivered"), 1):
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

    async def run(username, allowed):
        opts = StdioServerParameters(
            command=sys.executable,
            args=["control_mcp.py"],
            env={
                "FINDINGHUB_USERNAME": username,
                "FINDINGHUB_PASSWORD": test_password,
                "FINDINGHUB_URL": url,
            },
        )
        async with stdio_client(opts) as (r, w), ClientSession(r, w) as session:
            await session.initialize()
            assert len((await session.list_tools()).tools) == 7

            async def call(name, fail=False, **kw):
                reply = await session.call_tool(name, kw)
                assert bool(reply.isError) == fail, name
                return reply.structuredContent

            if not allowed:
                await call("list_users", True)
                return
            assert (await call("identity"))["user"] == users[0]
            await call("list_users")
            project = await call("project_members", project_id=pid)
            args = dict(
                project_id=pid,
                user=users[2],
                role="member",
                expected_version=project["version"],
                idempotency_key=uid(),
            )
            await call("set_member", True, **args)
            await call("set_member", **args, confirm=True)
            assert api("get_project", keys[2])["members"][users[2]] == "member"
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

    asyncio.run(run(users[0], True))
    asyncio.run(run(users[1], False))


def test_imports(hub):
    c, users, keys, web, pid, api = hub
    data = [dict(content=f"Q%_中文{i}") for i in range(20)] + [
        {},
        dict(content="![a](missing.png)"),
        dict(content="Q%_中文1"),
    ]
    preview = api("preview_import", items=data)["items"]
    assert preview[-1]["duplicates"] and preview[-2]["missing"] and preview[20]["error"]
    assert api("search_findings", keyword="q%_中文")["total"] == 0
    j = api("create_import", items=data, source="qa")["id"]
    api("get_import", keys[1], 404, import_id=j)
    key = uid()
    for _ in range(2):
        assert api("resume_import", import_id=j, idempotency_key=key)["done"] == 20
    assert api("resume_import", import_id=j)["failed"] == 1
    assert (
        api("retry_import", import_id=j, items=[dict(row=21, content="recovered")])[
            "done"
        ]
        == 23
    )
    rows = api("get_import", import_id=j)["items"]
    assert api("search_findings", keyword="q%_中文")["total"] == 21
    assert not api("check_evidence", finding_ids=[rows[-2]["id"]])["ready"]
    assert (
        api("get_finding", finding_id=rows[0]["id"])["discoveries"][0]["source"] == "qa"
    )
    assert api("get_activity", operation="resume_import")["items"][0][
        "client"
    ].startswith("rest/")
    api("set_default_project", keys[1])
    assert (
        c.post(
            "/api/v1/findings/get_context", headers=headers(keys[1]), json={}
        ).json()["default_project_id"]
        == pid
    )
    api(
        "update_finding",
        keys[1],
        finding_id=rows[0]["id"],
        expected_version=1,
        content="changed",
    )
    assert api("search_findings", keyword="q%_中文")["total"] == 20


def test_import_targeted_retry_and_provenance(hub):
    c, users, keys, web, pid, api = hub
    job = api("create_import", items=[{}, dict(source_row=9)], source="selected.json")[
        "id"
    ]
    assert api("resume_import", import_id=job)["failed"] == 2
    patch = dict(row=2, client_ref="fragment9", content="corrected")
    api("retry_import", import_id=job, items=[patch, patch], code=400)
    result = api("retry_import", import_id=job, items=[patch])
    assert result["failed"] == 1 and len(result["items"]) == 1
    row = result["items"][0]
    assert (
        row["source_row"] == 9
        and row["version"] == 1
        and row["client_ref"] == "fragment9"
    )
    assert api("get_import", import_id=job)["items"][0]["attempts"] == 1
    assert api("get_finding", finding_id=row["id"])["discoveries"][0]["row"] == 9
    api("retry_import", import_id=job, items=[patch], code=400)


def test_default_archive(hub):
    c, users, keys, web, pid, api = hub
    p = c.post(
        "/api/v1/projects/create_project",
        headers=headers(keys[1]),
        json=dict(name="archive-default", idempotency_key=uid()),
    ).json()

    def request(group, name, **data):
        r = c.post("/api/v1/" + group + "/" + name, headers=headers(keys[1]), json=data)
        assert r.is_success
        return r.json()

    request(
        "projects", "set_default_project", project_id=p["id"], idempotency_key=uid()
    )
    assert request("findings", "get_context")["default_project_id"] == p["id"]
    assert c.post(
        "/api/v1/projects/archive_project",
        headers=headers(web),
        json=dict(project_id=p["id"], expected_version=1, idempotency_key=uid()),
    ).is_success
    assert request("findings", "get_context")["default_project_id"] is None


def test_mcp_config_download(hub, tmp_path):
    import base64, json, tomllib
    from pathlib import Path
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            args=["--host-resolver-rules=MAP hub.test 127.0.0.1", "--no-proxy-server"],
            channel="chrome"
            if sys.platform == "win32" or shutil.which("google-chrome")
            else None,
        )
        page = browser.new_page()
        page.set_default_timeout(6000)
        http_url = url.replace("127.0.0.1", "hub.test")
        page.goto(http_url)
        assert not page.evaluate("window.isSecureContext")
        page.get_by_placeholder("账号", exact=True).fill("admin")
        page.get_by_placeholder("平台密码", exact=True).fill(test_password)
        page.get_by_role("button", name="登录", exact=True).click()
        page.locator("nav button").last.click()
        page.get_by_role("tab", name="Agent 接入").click()
        page.locator(".skill code").first.wait_for()
        assert (
            page.locator(".skill code").first.evaluate(
                "e=>parseFloat(getComputedStyle(e).paddingTop)"
            )
            <= 3
        )
        assert page.locator(".skill pre").first.evaluate(
            "e=>e.scrollWidth <= e.clientWidth"
        )
        with page.expect_download() as bundle:
            page.get_by_role("button", name="下载项目级 Skill").click()
        with zipfile.ZipFile(bundle.value.path()) as z:
            assert (
                json.loads(z.read(".agents/skills/findinghub/config.json"))["origin"]
                == http_url
            )
            skill = z.read(".agents/skills/findinghub/SKILL.md").decode()
            assert "find_duplicates" in skill and "merge_findings" in skill
            assert "批次对话与提醒" in skill and "confirm=true" in skill
        page.get_by_role("button", name="MCP 配置", exact=True).click()
        field = page.get_by_placeholder("再次输入平台密码")
        generate = page.get_by_role("button", name="一键生成 MCP 配置")
        field.fill("wrong")
        generate.click()
        page.get_by_text("账号验证失败，请检查平台密码").wait_for()
        assert not page.get_by_role("button", name="下载配置文件", exact=True).count()
        for client in ("DSH", "Codex", "Claude Code"):
            if client != "DSH":
                page.locator(".setup .el-select").click()
                page.locator(".el-select-dropdown__item").filter(
                    has_text=client
                ).last.click()
            field.fill(test_password)
            generate.click()
            with page.expect_download() as event:
                page.get_by_role("button", name="下载配置文件").click()
            download = event.value
            path = tmp_path / download.suggested_filename
            download.save_as(path)
            raw = path.read_text(encoding="utf8")
            assert test_password not in raw and not field.input_value()
            if client == "DSH":
                assert raw.startswith("- insert:") and http_url + "/mcp" in raw
                headers = {
                    "Authorization": json.loads(raw.split("Authorization: ")[1]),
                    "X-Client": "DSH",
                }
                cli = shutil.which("dsh") or str(
                    Path(os.getenv("APPDATA", "")) / "npm" / "dsh.cmd"
                )
                if Path(cli).is_file():
                    home = tmp_path / "isolated"
                    home.mkdir()
                    (home / "cordis.patch.yml").write_text(raw, encoding="utf8")
                    output = subprocess.run(
                        [cli, "web", "--dump-config"],
                        env={**os.environ, "DSH_HOME": str(home)},
                        capture_output=True,
                        timeout=30,
                    )
                    assert output.returncode == 0 and b"mcp-findinghub" in output.stdout
            elif client == "Codex":
                cfg = tomllib.loads(raw)["mcp_servers"]["findinghub"]
                assert cfg["url"] == http_url + "/mcp"
                headers = cfg["http_headers"]
            else:
                cfg = json.loads(raw)["mcpServers"]["findinghub"]
                assert cfg["url"] == http_url + "/mcp" and cfg["type"] == "http"
                headers = cfg["headers"]
            assert headers["X-Client"] == client
            assert (
                base64.b64decode(headers["Authorization"].split()[1]).decode()
                == "admin:" + test_password
            )

            async def verify_connection():
                async with (
                    httpx.AsyncClient(headers=headers, trust_env=False) as http,
                    # Only Chrome maps hub.test. Exercise the generated credentials on the same local server.
                    streamable_http_client(url + "/mcp", http_client=http) as (r, w, _),
                    ClientSession(r, w) as session,
                ):
                    await session.initialize()
                    result = await session.call_tool("get_context", {})
                    assert result.structuredContent["user"] == "admin"

            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(asyncio.run, verify_connection()).result(timeout=30)
        browser.close()


def test_workspace_skill(hub, tmp_path):
    import ast, json
    from pathlib import Path

    c, users, keys, web, pid, api = hub
    route = "/api/v1/skill/download"
    assert c.post(route, headers=headers("invalid")).status_code == 401
    assert (
        c.post(
            route, headers={**headers(keys[1]), "Origin": "https://another.invalid"}
        ).status_code
        == 400
    )
    response = c.post(route, headers=headers(keys[1]))
    assert (
        response.status_code == 200 and response.headers["cache-control"] == "no-store"
    )
    report = tmp_path / "报告"
    code = tmp_path / "代码"
    for directory in (report, code):
        (directory / ".git").mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
        assert all(
            x.startswith(".agents/skills/findinghub/") and ".." not in x
            for x in z.namelist()
        )
        assert all(
            test_password.encode() not in z.read(x)
            and keys[1].encode() not in z.read(x)
            for x in z.namelist()
        )
        z.extractall(report)
    directory = report / ".agents/skills/findinghub"
    assert json.loads((directory / "config.json").read_text(encoding="utf8")) == dict(
        user=users[1], origin=url
    )
    # A new colleague can read the guide directly from the unpacked Skill before login.
    guide = directory / "references/guide.md"
    assert (
        guide.read_bytes()
        == (
            Path(__file__).resolve().parents[1]
            / "backend/skill_package/findinghub/references/guide.md"
        ).read_bytes()
    )
    assert "references/guide.md" in (directory / "SKILL.md").read_text(encoding="utf8")
    assert url not in guide.read_text(encoding="utf8") and users[
        1
    ] not in guide.read_text(encoding="utf8")
    script = directory / "scripts/hub.py"
    ast.parse(script.read_text(encoding="utf8"), feature_version=(3, 10))
    env = {
        **os.environ,
        "HOME": str(tmp_path),
        "USERPROFILE": str(tmp_path),
        "PYTHONUTF8": "1",
    }

    def run(*args, body=None, fail=False, cwd=report):
        command = [sys.executable, str(script), *args]
        data = json.dumps(body or {})
        if args[0] == "login":
            command = [
                sys.executable,
                "-c",
                "import sys,runpy,getpass;sys.argv=sys.argv[1:];sys.stdin.isatty=lambda:True;getpass.getpass=lambda prompt:sys.stdin.read();runpy.run_path(sys.argv[0],run_name='__main__')",
                str(script),
                "login",
            ]
            data = test_password
        proc = subprocess.run(
            command,
            env=env,
            cwd=cwd,
            input=data,
            capture_output=True,
            text=True,
            encoding="utf8",
            timeout=30,
        )
        assert test_password not in proc.stdout + proc.stderr
        assert bool(proc.returncode) == fail, proc.stderr
        return proc.stderr if fail else json.loads(proc.stdout)

    config = directory / "config.json"
    original = config.read_bytes()
    try:
        config.write_text(
            json.dumps(dict(user=users[1], origin="http://hub.test:18765")),
            encoding="utf8",
        )
        assert "record_written_report" in run("tools")
        for origin in [
            "file://hub.test",
            "http://user@hub.test",
            "http://hub.test/path",
            "http://hub.test:65536",
        ]:
            config.write_text(
                json.dumps(dict(user=users[1], origin=origin)), encoding="utf8"
            )
            run("tools", fail=True)
    finally:
        config.write_bytes(original)
    run("status", fail=True)
    run("login")
    run("status", cwd=code, fail=True)
    second = run(
        "call", "create_project", body=dict(name="第二份台账", idempotency_key=uid())
    )["id"]
    status = run("status")
    assert status["user"] == users[1] and {pid, second} <= {
        p["id"] for p in status["projects"]
    }
    run("call", "set_default_project", body=dict(project_id=pid, idempotency_key=uid()))
    assert run("call", "get_project")["id"] == pid
    assert run("--project", second, "call", "get_project")["id"] == second
    (report / "sample.txt").write_text("sample", encoding="utf8")

    def other(*args, **kw):
        return run("--project", second, *args, **kw)

    aid = other("upload", "sample.txt", "evidence.txt")["attachment_id"]
    fid = other(
        "call",
        "create_finding",
        body=dict(content="fixture", attachment_ids=[aid], idempotency_key=uid()),
    )["id"]
    matches = run(
        "call", "search_all_findings", body=dict(keyword="evidence.txt", full_text=True)
    )
    assert any(
        item["id"] == fid and item["project_id"] == second for item in matches["items"]
    )
    assert other("call", "check_evidence", body=dict(finding_ids=[fid]))["ready"]
    other("download", aid, "../escape.txt", fail=True)
    other("download", aid, "download.txt")
    assert (report / "download.txt").read_bytes() == b"sample"
    job = other(
        "call",
        "export_findings",
        body=dict(finding_ids=[fid], expected_versions={fid: 1}, idempotency_key=uid()),
    )
    for _ in range(20):
        result = other("fetch", job["export_id"], "materials.zip")
        if "saved" in result:
            break
        time.sleep(0.2)
    with zipfile.ZipFile(report / "materials.zip") as z:
        assert z.read("F-00001/evidence.txt") == b"sample"
    assert other("call", "get_activity", body=dict(client="rest/FindingHub-Skill"))[
        "items"
    ]
    assert other("call", "search_findings", body=dict(queue="available"))["total"] == 1
    claimed = other(
        "call",
        "claim_finding",
        body=dict(finding_id=fid, expected_version=1, idempotency_key=uid()),
    )
    inbox = other("inbox")
    assert inbox["project_id"] == second and inbox["total"] == 1
    assert inbox["items"][0]["version"] == claimed["version"]
    assert other("inbox", "incoming")["total"] == 0
    result = other(
        "call",
        "record_written_report",
        body=dict(
            name="本机成品",
            finding_ids=[fid],
            expected_versions={fid: claimed["version"]},
            idempotency_key=uid(),
        ),
    )
    assert (
        other("call", "get_report", body=dict(report_id=result["id"]))["items"][0][
            "status"
        ]
        == "drafted"
    )
    run("logout")
    run("status", fail=True)
    provider = (
        Path(os.environ.get("APPDATA", ""))
        / "npm/node_modules/@deepseek-ai/dsh/node_modules/@deepseek-ai/dsh-skill-filesystem/lib/index.js"
    )
    if provider.is_file():
        subprocess.run(
            [
                "node",
                "--input-type=module",
                "-e",
                """
            import assert from 'node:assert/strict'
            const {FileSystemSkillProvider}=await import(process.argv[1])
            const [report,code]=process.argv.slice(2)
            const {Context}=await import(new URL("../../cordis/lib/index.js",process.argv[1]))
            const ctx=new Context()
            const provider=new FileSystemSkillProvider(ctx,{signal:new AbortController().signal,invalidate(){}},{watch:false,dshHome:code,agentsHome:code})
            for(const cwd of [code,report,code]){
                const list=await provider.list({cwd})
                assert.equal((list.candidates??list).some(s=>s.name==="findinghub"),cwd===report)
            }
            await provider.dispose()
            await ctx.fiber.dispose()
        """,
                provider.as_uri(),
                str(report),
                str(code),
            ],
            env=env,
            check=True,
            timeout=20,
        )


def test_direct_delivery(hub):
    _, _, keys, _, pid, api = hub
    a, b = [
        api("create_finding", content="direct delivery " + str(i))["id"]
        for i in range(2)
    ]
    r = api("create_report", purpose="regular", name="direct", finding_ids=[a, b])["id"]

    def update(status, version, code=200, **options):
        return api(
            "update_report_items",
            report_id=r,
            expected_version=version,
            items=[dict(finding_id=a, status=status)],
            code=code,
            **options,
        )

    update("delivered", 1, 409, confirm=True)
    update("drafted", 1)
    update("reviewed", 2, 400)
    update("delivered", 2, 403)
    api(
        "update_report_status",
        report_id=r,
        status="delivered",
        expected_version=2,
        confirm=True,
        code=409,
    )
    assert api("get_report", report_id=r)["version"] == 2
    asyncio.run(
        remote(
            keys[0],
            "update_report_items",
            project_id=pid,
            report_id=r,
            expected_version=2,
            items=[dict(finding_id=a, status="delivered")],
            confirm=True,
            idempotency_key=uid(),
        )
    )
    items = api("get_report", report_id=r)["items"]
    assert items[0]["delivered_at"] and [i["status"] for i in items] == [
        "delivered",
        "planned",
    ]
    assert api("search_findings", report_id=r, queue="review")["total"] == 0


def test_optional_evidence_and_batch_versions(hub):
    _, _, _, _, _, api = hub
    before = api("get_statistics")["incomplete"]
    api("create_finding", title="  ", content=" ", code=400)
    preview = api("preview_import", items=[dict(title="仅有标题")])["items"][0]
    assert preview["status"] == "new" and not preview["missing"]
    a = api("create_finding", title="仅有标题")["id"]
    b = api("create_finding", content="文字说明")["id"]
    assert api("check_evidence", finding_ids=[a, b])["ready"]
    r = api("create_report", name="审核材料", purpose="regular", finding_ids=[a, b])[
        "id"
    ]
    api("update_finding", finding_id=a, expected_version=1, content="补充说明")
    row = api("get_report", report_id=r)["items"][0]
    assert row["revision"] == 1 and row["current_version"] == 2
    assert not row["data"]["content"]
    assert api("check_evidence", report_id=r)["ready"]
    for expected, code in [(1, 409), (2, 200)]:
        api(
            "update_report_items",
            report_id=r,
            expected_version=1,
            code=code,
            items=[dict(finding_id=a, refresh=True, expected_version=expected)],
        )
    assert api("get_report", report_id=r)["items"][0]["data"]["content"] == "补充说明"
    for version, stage in enumerate(("drafted", "delivered"), 2):
        api(
            "update_report_status",
            report_id=r,
            expected_version=version,
            status=stage,
            confirm=True,
        )
    batch = next(i for i in api("list_reports")["items"] if i["id"] == r)
    assert (
        batch["counts"] == dict(planned=0, drafted=0, delivered=2)
        and batch["round"] == 1
    )
    assert api("get_statistics")["incomplete"] == before
    assert api("search_findings", report_id=r, queue="incomplete")["total"] == 0


def test_pool_handoff(hub):
    _, users, keys, _, pid, api = hub
    member = keys[1]
    a, b, c, d = [
        api("create_finding", title="分工演示" + str(i))["id"] for i in range(4)
    ]
    old = api("create_report", name="旧计划", purpose="regular", finding_ids=[a, b])[
        "id"
    ]

    def queue(q, key=member):
        return {
            i["id"]
            for i in api("search_findings", key, keyword="分工演示", queue=q)["items"]
        }

    def entries(ids, ver, **extra):
        return [dict(finding_id=i, expected_version=ver, **extra) for i in ids]

    assert queue("available") == {a, b, c, d}
    api("batch_manage_findings", member, action="claim", items=entries([a, b, c, d], 1))
    assert queue("claimed") == {a, b, c, d}
    api(
        "update_report_status",
        report_id=old,
        expected_version=1,
        status="drafted",
        code=409,
    )
    args = dict(name="成品一", finding_ids=[a, c], expected_versions={a: 2, c: 2})
    api("record_written_report", code=403, **args)
    api(
        "record_written_report",
        member,
        409,
        **{**args, "expected_versions": {a: 2, c: 1}},
    )
    assert api("get_report", report_id=old)["version"] == 1
    token = uid()
    rec = asyncio.run(
        remote(
            member,
            "record_written_report",
            project_id=pid,
            idempotency_key=token,
            **args,
        )
    )
    assert (
        api("record_written_report", member, idempotency_key=token, **args)["id"]
        == rec["id"]
    )
    api("record_written_report", member, 409, **args)
    assert queue("claimed") == {b, d}
    assert queue("review") == {a, c}
    assert any(
        r["id"] == rec["id"] and r["created_at"] for r in api("list_reports")["items"]
    )
    api("release_finding", member, 409, finding_id=a, expected_version=2)
    api("release_finding", code=403, finding_id=b, expected_version=2)
    api("release_finding", member, finding_id=b, expected_version=2)
    assert queue("available") == {b}
    previous = api("get_report", report_id=old)
    assert (
        previous["cancelled"] and previous["history"][-1]["items"][0]["finding_id"] == b
    )
    api("claim_finding", finding_id=b, expected_version=3)
    api(
        "release_finding",
        member,
        403,
        finding_id=b,
        expected_version=4,
        reason="not mine",
    )
    api(
        "assign_finding",
        member,
        403,
        finding_id=b,
        expected_version=4,
        reason="not mine",
        assignee=users[1],
    )
    api(
        "batch_manage_findings",
        member,
        action="assign",
        items=entries([d], 2, assignee="admin", reason="交接"),
    )
    assert queue("claimed", keys[0]) == {b, d}
    assert queue("incoming", keys[0]) == {d}
    assert not queue("incoming")
    incoming = asyncio.run(
        remote(
            keys[0],
            "search_findings",
            project_id=pid,
            queue="incoming",
            keyword="分工演示",
        )
    )
    handoff = incoming["items"][0]["handoff"]
    assert handoff["by"] == handoff["previous_assignee"] == users[1]
    assert handoff["reason"] == "交接"
    stats = api("get_statistics")
    assert stats["incoming"] == api("search_findings", queue="incoming")["total"]
    assert sum(stats["workload"].values()) == stats["writing"]
    api(
        "batch_manage_findings",
        action="assign",
        items=entries([d], 3, assignee=users[1], reason="调整"),
    )
    assert queue("incoming") == {d} and not queue("incoming", keys[0])
    api(
        "batch_manage_findings",
        action="release",
        items=entries([d], 4, reason="人员调整"),
    )
    assert queue("available") == {d}
    assert not api("get_finding", finding_id=d).get("handoff")
    assert not queue("incoming")
    api(
        "update_report_status",
        member,
        report_id=rec["id"],
        expected_version=rec["version"],
        status="delivered",
        confirm=True,
    )
    assert not queue("review")
    api("claim_finding", member, 409, finding_id=a, expected_version=2)


def test_handoff_preserves_sibling_plan(hub):
    _, users, keys, _, _, api = hub
    a, b = [api("create_finding", title=uid())["id"] for _ in range(2)]
    report = api("create_report", name=uid(), purpose="regular", finding_ids=[a, b])
    assert users[1] in api("get_project")["active_members"]
    api("claim_finding", finding_id=a, expected_version=1)
    api(
        "assign_finding",
        finding_id=a,
        expected_version=2,
        assignee=users[1],
        reason="续写",
    )
    api("update_finding", keys[1], finding_id=a, expected_version=3, title="补充")
    assert api("get_finding", finding_id=a)["handoff"]["reason"] == "续写"
    api("release_finding", keys[1], finding_id=a, expected_version=4)
    after = api("get_report", report_id=report["id"])
    assert not after["cancelled"]
    assert [item["finding_id"] for item in after["items"]] == [b]
    assert api("get_finding", finding_id=b)["version"] == 1
    api("claim_finding", finding_id=b, expected_version=1)
    api(
        "assign_finding",
        finding_id=b,
        expected_version=2,
        assignee=users[1],
        reason="补写",
    )
    query = dict(keyword=api("get_finding", finding_id=b)["number"], queue="incoming")
    assert api("search_findings", keys[1], **query)["total"] == 1
    api(
        "record_written_report",
        keys[1],
        finding_ids=[b],
        expected_versions={b: 3},
        name=uid(),
    )
    assert api("search_findings", keys[1], **query)["total"] == 0


def test_stale_claim_scope():
    from backend.db import now
    from backend.service import search

    f = dict(
        id="a",
        title="demo",
        number="F",
        created_at=now(-12),
        claimed_at=now(-8),
        assignee="writer",
        archived=None,
        merged_into=None,
        discoveries=[],
        tags=[],
        attachment_ids=[],
        retests=[],
        relations=[],
    )
    p = dict(findings={"a": f}, reports={})

    def stale(user, admin=False):
        return search(p, dict(queue="stale"), user, lead=admin)["total"]

    assert stale("writer") == stale("owner", True) == 1
    assert not stale("other")
    f["claimed_at"] = now()
    assert not stale("writer")


def test_paged_search_matches_filtered_search(hub):
    *_, api = hub
    term = "分页对照%_"
    rows = api(
        "batch_create_findings",
        items=[dict(title=term + str(i)) for i in range(5)],
    )["items"]
    api("archive_finding", finding_id=rows[2]["id"], expected_version=1)
    for order in ("asc", "desc"):
        for archived in (False, True):
            filters = dict(keyword=term, include_archived=archived, sort=order, limit=2)
            found = []
            while True:
                page = api("search_findings", **filters)
                numbered = {**filters, "page_number": len(found) // 2 + 1}
                numbered.pop("cursor", None)
                for options in (filters, numbered):
                    reference = api("search_findings", tags=[], **options)
                    direct = api("search_findings", **options)
                    for key in ("items", "next_cursor", "total"):
                        assert page[key] == reference[key] == direct[key]
                found.extend(item["id"] for item in page["items"])
                if not page["next_cursor"]:
                    break
                filters["cursor"] = page["next_cursor"]
            expected = [r["id"] for i, r in enumerate(rows) if archived or i != 2]
            assert sorted(found) == sorted(expected)
            numbered["page_number"] = 100
            assert api("search_findings", **numbered)["items"] == page["items"]
    api("search_findings", code=400, page_number=0)
    api("search_findings", code=400, page_number=1, cursor=rows[0]["id"])
    api("search_findings", code=400, keyword=term, cursor=rows[2]["id"])
    api("search_findings", code=400, keyword=term, limit=0)
    api("claim_finding", finding_id=rows[0]["id"], expected_version=1)
    for filters in (
        dict(assignee="admin"),
        dict(unclaimed=True),
        dict(created_by="admin", unclaimed=True),
    ):
        args = dict(keyword=term, limit=2, **filters)
        page = api("search_findings", **args)
        reference = api("search_findings", tags=[], **args)
        for key in ("items", "total", "next_cursor"):
            assert page[key] == reference[key]


def test_skill_credential_lifetime_and_revocation(hub, monkeypatch):
    from backend.db import Token, token_hash
    from sqlalchemy import select

    monkeypatch.setenv("ADMIN_PASSWORD", test_password)
    c, users, keys, web, pid, api = hub
    name = uid()

    def control(op, key, **args):
        return c.post("/api/v1/control/" + op, headers=headers(key), json=args)

    assert control("create_user", web, user=name, password=test_password).is_success

    def issue(previous=""):
        response = c.post(
            "/api/v1/skill/login",
            headers=headers(previous),
            json={"username": name, "password": test_password},
        )
        assert response.headers["cache-control"] == "no-store"
        assert "set-cookie" not in response.headers
        return response.json()["credential"]

    def status(key):
        return c.post(
            "/api/v1/findings/get_context", headers=headers(key), json={}
        ).status_code

    first = issue()
    with Session(engine) as s:
        record = s.scalar(select(Token).where(Token.hash == token_hash(first)))
        assert record.scope == "skill" and record.expires is None
        assert s.scalar(select(Token).where(Token.hash == token_hash(web))).expires
    assert status(first) == 200
    assert control("users", first).status_code == 403
    assert control("revoke_skills", first).status_code == 403
    second = issue(first)
    assert status(first) == 401 and status(second) == 200
    third = issue()
    assert control("logout", second).is_success
    assert status(second) == 401 and status(third) == 200
    browser = c.post(
        "/api/v1/login", json=dict(username=name, password=test_password)
    ).cookies["hub"]
    assert control("revoke_skills", browser).is_success
    assert status(third) == 401 and status(browser) == 200
    fourth = issue()
    assert control("reset_password", web, user=name, password=uid()).is_success
    assert status(fourth) == status(browser) == 401


def test_pool_progress_counts(hub):
    *_, api = hub
    stats = api("get_statistics")
    stages = ("available", "writing", "review", "delivered")
    for stage in stages:
        assert api("search_findings", queue=stage)["total"] == stats[stage]
    assert sum(stats[k] for k in stages) == stats["unique"]


def test_extended_search_and_timezone(hub):
    c, users, keys, web, pid, api = hub
    assert api("get_project")["timezone"] == "Asia/Shanghai"
    term = uid()
    x = api(
        "create_finding",
        title=term,
        content="文档 192.0.2.10:8443 https://demo.example.org/orders?ref=one",
        metadata={
            "nested": {"marker": "文件样例"},
            "root_cause": "字段缺失",
            "type": "数据校验",
        },
    )["id"]
    api(
        "add_discovery",
        finding_id=x,
        expected_version=1,
        content="原始材料独有",
        source_ref="外部文档",
    )
    y = api(
        "create_finding",
        title="其他标题",
        content="https://demo.example.org/orders?ref=two",
        metadata={"根因": "字段缺失", "类型": "数据校验"},
    )["id"]
    candidates = api("find_duplicates", finding_id=x)
    assert candidates["items"][0]["id"] == y
    assert set(candidates["items"][0]["reasons"]) >= {
        "资产相同",
        "接口相同",
        "参数相同",
        "根因相同",
        "漏洞类型相同",
    }

    def hits(**kw):
        return api("search_findings", **kw)["total"]

    assert hits(keyword=term, asset="192.0.2.1") == 0
    assert hits(keyword=term, asset="192.0.2.10", port=8443) == 1
    assert hits(keyword=term, asset="192.0.2.0/24", port=443) == 0
    assert (
        hits(
            keyword=term,
            asset="192.0.2.0/24",
            all_terms=["原始材料独有", "文件样例"],
            any_terms=["外部文档", "abc"],
        )
        == 1
    )
    assert not hits(keyword=term, exclude_terms=["文件样例"])
    assert hits(asset="*.example.org", any_terms=[term]) == 1
    assert hits(asset="demo.example.org", keyword=term) == 1
    assert not hits(asset="example.org", keyword=term)
    assert hits(keyword="原始材料独有", full_text=True) == 1
    api("search_findings", code=400, asset="192.0.2.999")
    api("search_findings", code=422, port=65536)

    def call(n, **kw):
        group = "projects" if n.endswith("_project") else "findings"
        r = c.post("/api/v1/" + group + "/" + n, headers=headers(web), json=kw)
        assert r.is_success, r.text
        return r.json()

    r = c.post(
        "/api/v1/projects/create_project",
        headers=headers(web),
        json=dict(name="其他台账", timezone="Europe/London", idempotency_key=uid()),
    )
    other = r.json()["id"]
    assert call("get_project", project_id=other)["timezone"] == "Europe/London"
    call(
        "update_project",
        project_id=other,
        timezone="Asia/Shanghai",
        expected_version=1,
        idempotency_key=uid(),
    )
    assert call("get_project", project_id=other)["timezone"] == "Asia/Shanghai"
    call("create_finding", project_id=other, title=term, idempotency_key=uid())
    invalid = c.post(
        "/api/v1/findings/search_all_findings",
        headers=headers(web),
        json=dict(cursor=""),
    )
    assert invalid.status_code == 400 and invalid.json()["code"] == "invalid_cursor"
    first = call("search_all_findings", keyword=term, limit=1)
    second = call(
        "search_all_findings", keyword=term, limit=1, cursor=first["next_cursor"]
    )
    assert first["total"] == second["total"] == 2
    assert {first["items"][0]["project_id"], second["items"][0]["project_id"]} == {
        pid,
        other,
    }
    assert not second["next_cursor"]
    member = asyncio.run(remote(keys[1], "search_all_findings", keyword=term))
    assert member["total"] == 1 and member["items"][0]["project_id"] == pid
    assert not asyncio.run(remote(keys[2], "search_all_findings", keyword=term))[
        "total"
    ]


def test_asset_boundaries():
    from backend.searching import matches_query

    def match(text, **kwargs):
        return matches_query(kwargs, {})(
            dict(title=text, number="F-00001", attachment_ids=[], discoveries=[])
        )

    assert match("192.0.2.1.", asset="192.0.2.1")
    assert match("https://[2001:db8::1]:443", asset="2001:db8::/64", port=443)
    assert match("https://STORE.EXAMPLE.ORG:443", asset="*.example.org", port=443)
    assert not match("文档编号:443", port=443)
    assert not match("https://example.org:4430", port=443)
    assert not match("unrelated-example.org", asset="example.org")


def test_explicit_asset_links(hub):
    _, _, keys, _, pid, api = hub
    company = "示例 " + uid()
    ip = "192.0.2.76"
    a = asyncio.run(
        remote(
            keys[0],
            "create_finding",
            project_id=pid,
            idempotency_key=uid(),
            title="资料甲",
            asset_ips=[ip, "2001:0db8::7", ip],
            asset_hosts=["APP.Example.org.", "app.example.org", "worker-1"],
            asset_companies=[company, " " + company.upper() + " "],
        )
    )["id"]
    b = api(
        "batch_create_findings",
        items=[
            dict(title="资料乙", asset_companies=[company], asset_hosts=["worker-1"])
        ],
    )["items"][0]["id"]
    c = api("create_finding", title="仅提及 " + ip, content=company)["id"]
    rows = api("search_findings", linked_ip=ip)["items"]
    assert [x["id"] for x in rows] == [a]
    assert rows[0]["asset_ips"] == [ip, "2001:db8::7"]
    assert rows[0]["asset_hosts"] == ["app.example.org", "worker-1"]
    assert rows[0]["asset_companies"] == [company]
    assert {x["id"] for x in api("search_findings", asset=ip)["items"]} == {a, c}
    assert (
        api(
            "search_findings",
            linked_ip="2001:db8::7",
            linked_host="WORKER-1",
            linked_company=company,
        )["total"]
        == 1
    )
    assert (
        api("search_findings", linked_host="app.example.org", keyword="资料甲")["total"]
        == 1
    )
    first = api("search_findings", linked_company=company.upper(), limit=1)
    second = api(
        "search_findings", linked_company=company, limit=1, cursor=first["next_cursor"]
    )
    assert first["total"] == second["total"] == 2
    assert {first["items"][0]["id"], second["items"][0]["id"]} == {a, b}
    for key, total in [(keys[1], 2), (keys[2], 0)]:
        result = asyncio.run(remote(key, "search_all_findings", linked_company=company))
        assert result["total"] == total
        assert all(
            row["asset_companies"] == [company] and row["project_id"] == pid
            for row in result["items"]
        )
    view = api("save_view", name=uid(), filters={"linked_company": company})
    assert view["filters"]["linked_company"] == company
    api("update_finding", finding_id=a, expected_version=1, asset_ips=[])
    before = api("get_finding", finding_id=a)
    assert not before["asset_ips"] and before["asset_companies"] == [company]
    assert before["revisions"][0]["asset_ips"] == rows[0]["asset_ips"]
    api("restore_revision", finding_id=a, expected_version=2, revision=1)
    assert api("get_finding", finding_id=a)["asset_ips"] == rows[0]["asset_ips"]
    for invalid in [
        dict(asset_ips=["192.0.2.0/24"]),
        dict(asset_hosts=["https://example.org"]),
        dict(asset_companies=["  "]),
        dict(asset_hosts=["host"] * 33),
    ]:
        api("create_finding", title="invalid", code=422, **invalid)


def test_finding_folders(hub):
    _, _, keys, _, pid, api = hub
    root = "专项%_" + uid()
    name = root + "/示例单位/192.0.2.1"
    ids = [
        api("create_finding", title=root, folder=path, tags=["保留标签"])["id"]
        for path in (
            name,
            root + " / 示例单位",
            root + "二",
            root.replace("%_", "12"),
            "",
        )
    ]
    unfiled = api("create_finding", title="无分类演示")
    assert api("get_finding", finding_id=unfiled["id"])["folder"] == ""
    counts = {x["folder"]: x["count"] for x in api("list_folders")["items"]}
    assert counts[root] == counts[root + "/示例单位"] == 2
    assert counts[name] == 1 and counts[""] >= 1
    page = api("search_findings", folder=root, limit=1)
    assert page["total"] == 2
    other = api("search_findings", folder=root, limit=1, cursor=page["next_cursor"])
    assert {page["items"][0]["id"], other["items"][0]["id"]} == set(ids[:2])
    for extra in [{}, {"tags": ["保留标签"]}, {"full_text": True}]:
        result = api("search_findings", folder="", keyword=root, **extra)
        assert [x["id"] for x in result["items"]] == [ids[-1]]
    assert api("save_view", name=uid(), filters={"folder": ""})["filters"] == {
        "folder": ""
    }
    assert (
        asyncio.run(remote(keys[1], "search_all_findings", folder=root))["total"] == 2
    )
    assert (
        asyncio.run(remote(keys[2], "search_all_findings", folder=root))["total"] == 0
    )
    api("update_finding", finding_id=ids[0], expected_version=1, title="改标题")
    assert api("get_finding", finding_id=ids[0])["folder"] == name
    items = [
        dict(finding_id=i, expected_version=1, folder="") for i in reversed(ids[:2])
    ]
    api("batch_update_findings", items=items, code=409)
    assert api("search_findings", folder=root)["total"] == 2
    items[1]["expected_version"] = 2
    api("batch_update_findings", items=items)
    assert api("search_findings", folder=root)["total"] == 0
    assert root not in [x["folder"] for x in api("list_folders")["items"]]
    assert api("get_finding", finding_id=ids[0])["tags"] == ["保留标签"]
    api("restore_revision", finding_id=ids[0], expected_version=3, revision=1)
    assert api("search_findings", folder=name)["total"] == 1
    api("create_finding", title="无效目录", folder="a//b", code=422)
