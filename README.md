# FindingHub

[中文快速开始](README.zh-CN.md) · [API map](docs/API.md) · [Validation and limitations](docs/STATUS.md)

A shared ledger for findings, evidence and revision-pinned report batches. Bring your own MCP client and keep report generation local. No model key required.

## Local start

Use Docker Compose with Linux containers. Run the second command once in a private terminal. It displays the initial 30-day administrator Web token. Store it securely and rotate it in Settings before expiration.

```sh
docker compose up -d --build --wait
docker compose exec hub python -m backend.db
```

Open [the ledger](http://127.0.0.1:18766), log in, create a project and issue a separate write token under 设置. Connect a Streamable HTTP client to `http://127.0.0.1:18766/mcp` with an Authorization Bearer header. Start with get_context and list_projects. Use HTTPS for a team deployment. [OpenAPI](http://127.0.0.1:18766/docs) is served by the same app.

## Verification

Install Python 3.14, Node 24+, Docker and the locked Python dependencies in a virtual environment. Install Chrome on Windows or run `python -m playwright install --with-deps chromium` on Linux. Run `python verify.py`. This builds the UI, runs tests using disposable PostgreSQL and restores the test backup into a second database. Port 18765 must be free.

