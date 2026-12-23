"""Optional local stdio adapter for FindingHub control-plane operations."""

import os
from pathlib import Path
from typing import Literal, Any
from urllib.parse import urlsplit

import httpx
from mcp.server.fastmcp import FastMCP

server = FastMCP(
    "FindingHub control",
    instructions="仅在用户明确指定账号、项目及变更范围时执行管理操作。不要请求或输出密码、令牌。",
)
base = os.getenv("FINDINGHUB_URL", "http://127.0.0.1:18766").rstrip("/")
origin = urlsplit(base)
if (
    (
        origin.scheme != "https"
        and not (
            origin.scheme == "http"
            and origin.hostname in {"localhost", "127.0.0.1", "::1"}
        )
    )
    or not origin.hostname
    or origin.username is not None
    or origin.query
    or origin.fragment
    or origin.path
):
    raise SystemExit("请指定 HTTPS 服务根地址或本机 HTTP 地址")
client = httpx.Client(base_url=base, trust_env=False, timeout=15)
credential = os.getenv("FINDINGHUB_WEB_TOKEN")


def secret(key):
    value = os.getenv("FINDINGHUB_" + key)
    if not value:
        raise ValueError("缺少本地环境变量 FINDINGHUB_" + key)
    return value


def send(path, data, token=None):
    try:
        r = client.post(
            "/api/v1/" + path,
            json=data,
            headers={"Authorization": "Bearer " + token, "X-Client": "web"}
            if token
            else {},
        )
        result = r.json()
    except httpx.HTTPError, ValueError:
        raise ValueError("无法确认请求结果，请核对服务和操作记录") from None
    if not r.is_success:
        raise ValueError(result.get("code", "request_failed"))
    return result


def invoke(op, **data):
    global credential
    if not credential:
        credential = send(
            "login", dict(username=secret("USERNAME"), password=secret("PASSWORD"))
        )["token"]
    return send(op, data, credential)


@server.tool()
def identity() -> dict[str, Any]:
    """确认本地管理连接的身份和权限。"""
    return invoke("findings/get_context")


@server.tool()
def project_members(project_id: str) -> dict[str, Any]:
    """查看项目成员与当前项目版本。"""
    return invoke("projects/get_project", project_id=project_id)


@server.tool()
def list_users() -> dict[str, Any]:
    """管理员列出实例用户。"""
    return invoke("control/users")


@server.tool()
def list_tokens() -> dict[str, Any]:
    """查看本人令牌元数据，不返回凭证。"""
    return invoke("control/tokens")


def change(op, key, confirm, **args):
    if confirm is not True or not key.strip() or len(key) > 150:
        raise ValueError("需要明确确认和唯一幂等键")
    return invoke("control/" + op, idempotency_key=key, **args)


@server.tool()
def set_member(
    project_id: str,
    user: str,
    role: Literal["lead", "reader", "contributor", "remove"],
    expected_version: int,
    idempotency_key: str,
    confirm: bool = False,
) -> dict[str, Any]:
    """项目负责人添加、调整或移除成员，先查项目版本。"""
    return change(
        "member",
        idempotency_key,
        confirm,
        project_id=project_id,
        user=user,
        role=role,
        expected_version=expected_version,
    )


@server.tool()
def set_account(
    action: Literal["create_user", "reset_password", "disable", "enable"],
    user: str,
    idempotency_key: str,
    confirm: bool = False,
) -> dict[str, Any]:
    """管理员创建、重置或启停账号。新密码由本地环境提供。"""
    args = {"user": user}
    if action in ("create_user", "reset_password"):
        if user != secret("TARGET_USER"):
            raise ValueError("账号与本地指定对象不一致")
        args["password"] = secret("NEW_PASSWORD")
    return change(action, idempotency_key, confirm, **args)


@server.tool()
def change_password(idempotency_key: str, confirm: bool = False) -> dict[str, Any]:
    """修改本人密码，成功后原凭证失效。管理员密码由部署配置管理。"""
    return change(
        "change_password",
        idempotency_key,
        confirm,
        current_password=secret("PASSWORD"),
        password=secret("NEW_PASSWORD"),
    )


@server.tool()
def revoke_token(
    token_id: str, idempotency_key: str, confirm: bool = False
) -> dict[str, Any]:
    """按 ID 撤销本人的指定令牌。"""
    return change("revoke", idempotency_key, confirm, id=token_id)


@server.tool()
def issue_token(
    scope: Literal["read", "write", "web"],
    days: int,
    idempotency_key: str,
    confirm: bool = False,
) -> dict[str, Any]:
    """为本人签发令牌，仅保存到预先指定的新文件，不返回明文。"""
    path = Path(secret("TOKEN_FILE"))
    if not path.is_absolute():
        raise ValueError("需要本机私有目录中的绝对路径")
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError:
        raise ValueError("令牌文件已存在或无法新建") from None
    try:
        with os.fdopen(fd, "w", encoding="utf8") as stream:
            result = change("issue", idempotency_key, confirm, scope=scope, days=days)
            if "token" not in result:
                raise ValueError("该请求已签发，请检查原文件或撤销后重新签发")
            stream.write(result.pop("token"))
        return result
    except Exception:
        path.unlink(missing_ok=True)
        raise


@server.tool()
def logout(idempotency_key: str, confirm: bool = False) -> dict[str, Any]:
    """注销当前管理连接所用的 Web 凭证。"""
    return change("logout", idempotency_key, confirm)


if __name__ == "__main__":
    server.run(transport="stdio")
