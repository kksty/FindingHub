"""FindingHub report workspace client. Python 3.10+, standard library only."""

import getpass
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import sys
import tempfile
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler

SKILL = Path(__file__).resolve().parents[1]
ROOT = SKILL.parents[2]
CONFIG = json.loads((SKILL / "config.json").read_text(encoding="utf8"))
TOOLS = json.loads((SKILL / "operations.json").read_text(encoding="utf8"))
ORIGIN, USER = CONFIG["origin"], CONFIG["user"]
KEY = hashlib.sha256(json.dumps([str(ROOT), ORIGIN, USER]).encode()).hexdigest()
CACHE = Path.home() / ".findinghub" / KEY
CLIENT = "FindingHub-Skill"
WINDOWS = sys.platform == "win32"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


HTTP = build_opener(ProxyHandler({}), NoRedirect())


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def protect(data, restore=False):
    # Windows DPAPI binds this credential to the current Windows user.
    import ctypes as c
    from ctypes import wintypes as w

    class Blob(c.Structure):
        _fields_ = [("size", w.DWORD), ("data", c.c_void_p)]

    buf = c.create_string_buffer(data)
    src = Blob(len(data), c.addressof(buf))
    dest = Blob()
    lib = c.windll.crypt32
    fn = lib.CryptUnprotectData if restore else lib.CryptProtectData
    require(
        fn(c.byref(src), None, None, None, None, 1, c.byref(dest)),
        "无法使用 Windows 凭据，请重新 login",
    )
    try:
        return c.string_at(dest.data, dest.size)
    finally:
        c.windll.kernel32.LocalFree(c.c_void_p(dest.data))


def request(path, headers, body=None, raw=None):
    require(path.startswith(("/api/v1/", "/transfer/")), "无效路径")
    h = {"X-Client": CLIENT, **headers}
    if raw is not None:
        req = Request(ORIGIN + path, data=raw, headers=h, method="PUT")
    elif body is None:
        req = Request(ORIGIN + path, headers=h)
    else:
        h["Content-Type"] = "application/json"
        req = Request(ORIGIN + path, data=json.dumps(body).encode(), headers=h)
    try:
        return HTTP.open(req, timeout=90)
    except HTTPError as exc:
        if exc.code == 401:
            raise SystemExit("登录过期或密码错误，请在本机终端运行 login")
        try:
            info = json.load(exc)
            details = {
                k: info[k]
                for k in ("code", "request_id", "version", "retryable", "assignee")
                if k in info
            }
        except (ValueError, TypeError):
            details = {}
        raise SystemExit(
            f"HTTP {exc.code} {json.dumps(details, ensure_ascii=False)}"
        ) from None
    except (URLError, TimeoutError):
        raise SystemExit(
            "连接失败，请检查平台地址和网络。写操作重试时沿用原幂等键。"
        ) from None


def login():
    print(f"平台 {ORIGIN}  账号 {USER}", file=sys.stderr)
    require(sys.stdin.isatty(), "请在自己的交互终端中登录")
    password = getpass.getpass("平台密码（不回显）: ")
    previous = {}
    if CACHE.is_file():
        try:
            previous = credentials()
        except (SystemExit, ValueError):
            # A fresh login also replaces legacy or unreadable local credentials.
            pass
    with request(
        "/api/v1/skill/login", previous, dict(username=USER, password=password)
    ) as resp:
        result = json.load(resp)
    require(result["user"] == USER, "登录账号不符")
    data = result["credential"].encode()
    require(data.startswith(b"skill."), "请先升级平台服务")
    if WINDOWS:
        data = protect(data)
    CACHE.parent.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=CACHE.parent, delete=False) as tmp:
        tmp.write(data)
    os.replace(tmp.name, CACHE)
    return {"user": USER, "login": "ok"}


def credentials():
    require(
        CACHE.is_file(),
        "请在报告项目终端运行 python .agents/skills/findinghub/scripts/hub.py login",
    )
    data = CACHE.read_bytes()
    if WINDOWS:
        data = protect(data, True)
    require(data.startswith(b"skill."), "请运行一次 login，升级为长期登录")
    return {"Cookie": "hub=" + data.decode()}


def call(name, args):
    require(name in TOOLS and isinstance(args, dict), "请检查操作名和 JSON 参数")
    spec = TOOLS[name]
    if "project_id" in spec["schema"]["properties"] and "project_id" not in args:
        pid = call("get_context", {}).get("default_project_id")
        require(pid, "未设置默认项目，请用 status 查看项目并传 project_id")
        args = {**args, "project_id": pid}
    with request(spec["path"], credentials(), args) as resp:
        return json.load(resp)


def local(path):
    p = (ROOT / path).resolve()
    require(
        p.is_relative_to(ROOT) and not p.is_relative_to(SKILL),
        "文件须位于报告项目内，不能放入 Skill 目录",
    )
    return p


def save_file(path, url):
    import shutil

    dest = local(path)
    require(url.startswith("/transfer/"), "无效下载地址")
    with request(url, credentials()) as resp, dest.open("xb") as f:
        try:
            shutil.copyfileobj(resp, f)
        except Exception:
            f.close()
            dest.unlink(missing_ok=True)
            raise
    return dict(saved=str(dest.relative_to(ROOT)))


def main(argv):
    require(
        Path.cwd().resolve() == ROOT
        and SKILL.relative_to(ROOT).as_posix() == ".agents/skills/findinghub",
        "请从安装 Skill 的报告项目根目录运行",
    )
    parts = urlsplit(ORIGIN)
    require(
        parts.hostname
        and not parts.path
        and not parts.query
        and not parts.fragment
        and parts.username is None
        and parts.scheme in ("http", "https")
        and (parts.port is None or parts.port > 0)
        and ORIGIN == f"{parts.scheme}://{parts.netloc}"
        and not any(c.isspace() or c in "\\%" for c in parts.netloc),
        "平台地址无效，请从平台重新下载 Skill",
    )
    if not argv or argv[0] == "help":
        return "login | logout | status | tools | describe NAME | call NAME [JSON_FILE] | [--project ID] inbox [incoming|claimed] [CURSOR] | fetch EXPORT_ID FILE | download ATTACHMENT_ID FILE | upload FILE RELATIVE_PATH"
    project = {}
    if argv[0] == "--project":
        require(len(argv) >= 3, "请提供 Hub 项目 ID 和命令")
        project = {"project_id": argv[1]}
        argv = argv[2:]
    cmd, *args = argv
    if cmd == "inbox":
        queue = args[0] if args else "claimed"
        require(
            len(args) <= 2 and queue in ("claimed", "incoming"),
            "请使用 inbox [incoming|claimed] [CURSOR]",
        )
        if not project:
            pid = call("get_context", {}).get("default_project_id")
            require(pid, "请显式传入 --project ID")
            project = {"project_id": pid}
        query = dict(**project, queue=queue, limit=100)
        if len(args) == 2:
            query["cursor"] = args[1]
        result = call("search_findings", query)
        keys = (
            "id",
            "number",
            "title",
            "version",
            "folder",
            "handoff",
            "note",
            "note_by",
            "note_at",
            "note_version",
            "stale",
            "missing_count",
            "deadline",
            "notified_at",
        )
        return dict(
            **project,
            queue=queue,
            total=result["total"],
            next_cursor=result.get("next_cursor"),
            items=[{key: row.get(key) for key in keys} for row in result["items"]],
        )
    if cmd == "login":
        return login()
    if cmd == "logout":
        if CACHE.exists():
            try:
                with request("/api/v1/control/logout", credentials(), {}):
                    pass
            except SystemExit as exc:
                print(
                    f"已清除本机登录，未确认服务端撤销。可在网页设置中撤销全部 Skill 登录。{exc}",
                    file=sys.stderr,
                )
            finally:
                CACHE.unlink(missing_ok=True)
        return {"logout": "ok"}
    if cmd == "status":
        return {
            **call("get_context", {}),
            "projects": call("list_projects", {})["items"],
        }
    if cmd == "tools":
        return list(TOOLS)
    if cmd == "describe" and len(args) == 1 and args[0] in TOOLS:
        return TOOLS[args[0]]
    if cmd == "call" and len(args) in (1, 2):
        raw = (
            local(args[1]).read_text(encoding="utf-8-sig")
            if len(args) == 2
            else (
                "{}"
                if sys.stdin.isatty()
                else sys.stdin.buffer.read().decode("utf-8-sig")
            )
        )
        body = json.loads(raw or "{}")
        require(isinstance(body, dict), "需要 JSON 对象")
        require(
            not project
            or body.get("project_id", project["project_id"]) == project["project_id"],
            "项目参数冲突",
        )
        result = call(args[0], {**body, **project})
        result.pop("url", None)
        return result
    require(
        cmd in ("fetch", "download", "upload") and len(args) == 2,
        "请运行 help 查看命令",
    )
    first, last = args
    if not project:
        pid = call("get_context", {}).get("default_project_id")
        require(pid, "请显式传入 --project ID")
        project = {"project_id": pid}
    if cmd == "fetch":
        result = call("get_export", dict(**project, export_id=first))
        if result["status"] != "ready":
            return result
        return dict(**save_file(last, result["url"]), missing=result.get("missing", []))
    if cmd == "download":
        info = call(
            "prepare_download",
            dict(**project, attachment_id=first, idempotency_key=str(uuid.uuid4())),
        )
        return save_file(last, info["url"])
    path = local(first)
    require(
        path.stat().st_size <= call("get_context", {})["max_bytes"], "文件超过平台上限"
    )
    data = path.read_bytes()
    up = call(
        "prepare_upload",
        dict(
            **project,
            path=last,
            size=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            media_type=mimetypes.guess_type(last)[0] or "application/octet-stream",
            idempotency_key=str(uuid.uuid4()),
        ),
    )
    require(up["url"].startswith("/transfer/"), "无效上传地址")
    with request(up["url"], {}, raw=data):
        pass
    return call(
        "complete_upload",
        dict(
            **project,
            attachment_id=up["attachment_id"],
            idempotency_key=str(uuid.uuid4()),
        ),
    )


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(json.dumps(main(sys.argv[1:]), ensure_ascii=False))
    except (ValueError, OSError, KeyError, TimeoutError) as exc:
        raise SystemExit(
            "请检查输入、文件路径及连接状态：" + type(exc).__name__
        ) from None
