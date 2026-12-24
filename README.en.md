# FindingHub

[中文快速开始](README.zh-CN.md) · [API map](docs/API.md) · [Validation and limitations](docs/STATUS.md)

Claim directly from the shared pool. The workspace Skill can record a completed report with `record_written_report` without creating a batch first. Unwritten items can be returned or transferred. Administrators can reclaim them with a reason. Seven-day reminders never release work automatically.

Evidence is optional. A title, text or attachment is sufficient to register a finding. Report batches keep their pinned revisions until explicitly refreshed.

A shared ledger for findings, evidence and revision-pinned report batches. Bring your own MCP client and keep report generation local. No model key required.

## Recommended for separate report and code workspaces

Download the project Skill from 平台设置 → Agent 接入. Extract the .agents directory into the root of the report workspace only. Run `python .agents/skills/findinghub/scripts/hub.py login` there using Python 3.10 or later. Verify with `status` and start a new DSH session in that directory. The same Skill can switch between all Hub projects available to the account. A default project is only a fallback. Keep code and reports in separate Git roots and disable any global FindingHub MCP connection. Sign in once after upgrading. The Skill uses a revocable credential with no fixed expiry. Windows protects it with DPAPI. Other systems use a private file. Keep passwords out of chat. Use `logout` to revoke the current login or revoke all Skill logins from Agent settings.

## Local start

Run `docker compose up -d --build --wait` with Linux containers. The local administrator login is `admin` / `FindingHub_2026!`. PostgreSQL uses `postgres` / `HubDB_2026!` on the private Compose network. Before sharing access, copy .env.example to .env, change ADMIN_PASSWORD and POSTGRES_PASSWORD, then run `docker compose up -d --wait`. This also updates existing database volumes. The Web session lasts 12 hours.

Under 平台设置 → 用户管理, the administrator can create personal accounts and reset passwords. Assign members per project under 项目设置 → 项目成员. Password resets and disabling an account end existing sessions. All project members can read and write. Only the built-in admin account can grant or revoke administrator privileges. Report delivery requires explicit confirmation.

Open [the ledger](http://127.0.0.1:18766), log in, create a project. Optionally connect a Streamable HTTP client to `http://127.0.0.1:18766/mcp` with HTTP Basic authentication and an X-Client name. Start with get_context and list_projects. Use HTTPS for a team deployment. [OpenAPI](http://127.0.0.1:18766/docs) is served by the same app.

## Verification

Install Python 3.14, Node 24+, Docker and the locked Python dependencies in a virtual environment. Install Chrome on Windows or run `python -m playwright install --with-deps chromium` on Linux. Run `python verify.py`. This builds the UI, runs tests using disposable PostgreSQL and restores the test backup into a second database. Port 18765 must be free.

