# 让 Agent 管理 FindingHub

日常查重、取回证据和写作进度使用 [业务 MCP](../README.md#接入个人-agent)。需要创建账号、管理项目成员或签发令牌时，给可信的本地 Agent 单独配置 `control_mcp.py`。它使用 stdio 与本地客户端通信，向现有服务发起受权限检查的请求，无需再开放端口。只读和读写业务令牌均不能调用管理接口。

## 第一次连接

1. 启动 FindingHub，在控制脚本所在电脑安装 Python 3.14。进入仓库根目录执行 `python -m venv .venv`，激活环境后执行 `python -m pip install -r requirements.txt`。
2. 在客户端新增 stdio 服务。命令使用虚拟环境 Python 的绝对路径，参数使用仓库中 `control_mcp.py` 的绝对路径。以下为常见客户端的结构示例，替换为本机路径。
3. 使用客户端的私密配置为该进程注入下表所需的环境变量。不要把密码、令牌写进对话、仓库或共享配置。只在管理任务期间启用该连接，限制可使用它的 Agent。
4. 让 Agent 先调用 `identity` 核对账号，再确认变更范围。写操作要求 `confirm=true` 和 `idempotency_key`。每个独立动作使用新键，同一会话的原请求重试沿用原键。版本冲突后重读，不要覆盖同事的变更。

```json
{
  "mcpServers": {
    "findinghub-control": {
      "command": "D:/FindingHub/.venv/Scripts/python.exe",
      "args": ["D:/FindingHub/control_mcp.py"],
      "env": {"FINDINGHUB_URL": "http://127.0.0.1:18766"}
    }
  }
}
```

| 配置 | 何时使用 |
| --- | --- |
| `FINDINGHUB_URL` | 默认本机 18766，填服务根地址，不含 /mcp。远程仅支持 HTTPS |
| `FINDINGHUB_WEB_TOKEN` | 可使用已有 Web 凭证，优先于用户名密码 |
| `FINDINGHUB_USERNAME`、`FINDINGHUB_PASSWORD` | 没有 Web 凭证时自动登录。修改本人密码也需要当前密码 |
| `FINDINGHUB_TARGET_USER`、`FINDINGHUB_NEW_PASSWORD` | 创建或重置账号前指定目标和新密码。修改本人密码只需要后者及当前密码 |
| `FINDINGHUB_TOKEN_FILE` | 签发令牌前指定本人私有目录下尚不存在的文件绝对路径。不要放在仓库内。Windows 请确保目录仅本人可读 |

## 不打开 Web 的操作示例

- **搭建团队**。用管理员身份连接，预设目标账号和初始密码。告诉 Agent「核对当前账号和用户列表，创建预设的测试员账号」。换目标前更换环境变量并重启管理连接。
- **连接业务 MCP**。用测试员自己的账号连接，指定令牌文件。告诉 Agent「给我签发一个有效期 7 天的读写业务令牌，只告诉我 ID 和过期时间」。令牌原文仅写入本地新文件，不进入工具返回值。将其通过客户端的密钥配置接入业务 MCP。管理连接和业务连接可以使用不同身份，分别核对。
- **分配项目权限**。通过业务 MCP 创建项目。用项目负责人的管理连接查询项目当前版本和成员，将已存在的账号加入为贡献者。普通管理员身份不会自动获得项目负责人权限。
- **结束管理**。可用 `logout` 注销当前 Web 凭证。修改密码会撤销旧凭证。换账号、切换令牌或凭证过期后，更新本地配置并重启 stdio 进程。

| 管理工具 | 作用 |
| --- | --- |
| `identity`、`project_members` | 确认身份、项目版本与成员 |
| `set_member` | 负责人添加、调整或移除其他成员，角色为 lead、contributor、reader 或 remove |
| `list_users`、`set_account` | 管理员查看用户、创建用户、重置密码、停用或启用账号 |
| `list_tokens`、`issue_token`、`revoke_token` | 查看本人令牌元数据，签发或撤销本人令牌 |
| `change_password`、`logout` | 修改普通账号自己的密码、注销当前凭证 |

数据库密码、初始管理员密码、网络和存储配置由部署环境管理，见[运维说明](OPS.md)。管理 MCP 不读取服务端配置文件。
