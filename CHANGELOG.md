# Unreleased

- Claim directly from the pool, hand off unfinished work, return it or reclaim it as an administrator. Surface seven-day reminders and record completed writing without a manual planning step.

- Made evidence optional, added title-only findings, import filters, dashboard alerts and report progress summaries. Report reads now load only the requested batch or a compact list. Refreshing a pinned item can check the expected finding version.

- Simplified reporting to planned → drafted → delivered. Existing reviewed items remain undelivered and retain their history.

- Added a downloadable workspace Skill for DSH and Codex with multi-project REST access, evidence retrieval and local login. MCP remains optional.

- Added import previews, resumable jobs, targeted retries, evidence checks, indexed substring search, client audit filters and per-account default projects.
- Replaced API tokens with account authentication. All project members now have write access. Review existing memberships before updating. The built-in admin can delegate administrator access.
- Added configurable scheduled backups, archive recovery tests and a pre-upgrade backup script. See [upgrade notes](docs/OPS.md) for migrations 004 and 005.

## Earlier changes

Initial shared ledger, Streamable HTTP MCP server, REST, Vue work queues, private file transfers, immutable report snapshots and PostgreSQL integration tests.

Added team password login, project roles, indexed per-entity persistence, recoverable streaming ZIP exports, atomic bulk actions, report review and DSH integration tests.
