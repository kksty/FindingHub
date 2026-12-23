# FindingHub

[中文快速开始](README.zh-CN.md) · [API map](docs/API.md) · [Validation and limitations](docs/STATUS.md)

A shared ledger for findings, evidence and revision-pinned report batches. Bring your own MCP client and keep report generation local. No model key required.

## Local start

Run `docker compose up -d --build --wait` with Linux containers. The local administrator login is `admin` / `FindingHub_2026!`. PostgreSQL uses `postgres` / `HubDB_2026!` on the private Compose network. Before sharing access, copy .env.example to .env, change ADMIN_PASSWORD and POSTGRES_PASSWORD, then run `docker compose up -d --wait`. This also updates existing database volumes. The Web session lasts 12 hours.

Under 设置 → 用户管理, the administrator can create personal accounts and reset passwords. Assign members per project under 项目成员. Password resets and disabling an account end existing sessions. All project members can read and write. Only the built-in admin account can grant or revoke administrator privileges. Report delivery requires explicit confirmation.

Open [the ledger](http://127.0.0.1:18766), log in, create a project. Connect a Streamable HTTP client to `http://127.0.0.1:18766/mcp` with HTTP Basic authentication and an X-Client name. Start with get_context and list_projects. Use HTTPS for a team deployment. [OpenAPI](http://127.0.0.1:18766/docs) is served by the same app.

## Verification

Install Python 3.14, Node 24+, Docker and the locked Python dependencies in a virtual environment. Install Chrome on Windows or run `python -m playwright install --with-deps chromium` on Linux. Run `python verify.py`. This builds the UI, runs tests using disposable PostgreSQL and restores the test backup into a second database. Port 18765 must be free.

