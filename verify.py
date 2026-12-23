"""Run against disposable PostgreSQL, with a second database for recovery."""

import os, subprocess, sys, tempfile, secrets, time, shutil, hashlib
from pathlib import Path


def run(*args, **kw):
    return subprocess.run(args, check=True, **kw)


def output(*args):
    return subprocess.check_output(args).decode().strip()


os.environ.pop("DB_PASSWORD", None)
python = sys.executable
npm = shutil.which("npm")
run(npm, "ci", "--ignore-scripts", cwd="tests/clients")
run(npm, "ci", cwd="frontend")
run(npm, "run", "build", cwd="frontend")
run(
    python,
    "-m",
    "ruff",
    "check",
    "--select",
    "F,E9",
    "backend",
    "migrations",
    "tests",
    "control_mcp.py",
)
run(
    python,
    "-m",
    "ruff",
    "format",
    "--check",
    "backend",
    "migrations",
    "tests",
    "control_mcp.py",
)
password = secrets.token_hex(24)
container = output(
    "docker",
    "run",
    "-d",
    "--rm",
    "-e",
    "POSTGRES_PASSWORD=" + password,
    "-p",
    "127.0.0.1::5432",
    "postgres:17",
)
db = ["docker", "exec", container]
try:
    port = output("docker", "port", container, "5432/tcp").split(":")[-1]
    os.environ["DATABASE_URL"] = (
        f"postgresql+psycopg://postgres:{password}@127.0.0.1:{port}/postgres"
    )
    for _ in range(60):
        if (
            subprocess.call(db + ["pg_isready", "-h", "127.0.0.1", "-U", "postgres"])
            == 0
        ):
            break
        time.sleep(1)
    with tempfile.TemporaryDirectory() as folder:
        data = Path(folder) / "data"
        os.environ["DATA_DIR"] = str(data)
        migrate = [python, "-m", "alembic", "upgrade", "head"]
        run(*migrate)
        run(python, "-m", "pytest", "-qs")
        run(*migrate)
        from backend.jobs import process, jobs
        from backend.db import now, engine
        from sqlalchemy import select, update

        # Persist a worker lease left by an interrupted process. A new process must resume it.
        with engine.begin() as conn:
            job = conn.execute(select(jobs)).first()
            job_state = job.payload
            job_state.update(status="running", lease_until=now(-1), progress=5)
            conn.execute(
                update(jobs).where(jobs.c.key == job.key).values(payload=job_state)
            )
        assert process()
        with engine.begin() as conn:
            assert (
                conn.scalar(select(jobs.c.payload).where(jobs.c.key == job.key))[
                    "status"
                ]
                == "ready"
            )
        run(*db, "mkdir", "/backup")
        run("docker", "cp", "backup.sh", container + ":/backup.sh")
        run("docker", "cp", str(data), container + ":/files")
        backup = [
            *db,
            "env",
            "PGUSER=postgres",
            "PGDATABASE=postgres",
            "bash",
            "/backup.sh",
        ]
        run(*backup, "upgrade")
        run(*backup, "tick")
        archive = output(*db, "ls", "/backup/daily")
        run(*backup, "tick")
        assert archive == output(*db, "ls", "/backup/daily")
        run(
            *db,
            "psql",
            "-U",
            "postgres",
            "-c",
            "update backup_policy set requested=true,keep_count=1",
        )
        run(*backup, "tick")
        latest = output(*db, "ls", "/backup/daily")
        assert latest != archive and len(latest.splitlines()) == 1
        run(*db, "tar", "-xzf", "/backup/daily/" + latest, "-C", "/tmp")
        run(*db, "sh", "-ec", "cd /tmp && sha256sum -c SHA256SUMS")
        run(*db, "createdb", "-U", "postgres", "restored")
        run(
            *db, "pg_restore", "-U", "postgres", "-e", "-d", "restored", "/tmp/hub.dump"
        )

        from backend.repository import load
        from backend.db import Project
        from sqlalchemy import create_engine

        def projects(name):
            db_engine = create_engine(engine.url.set(database=name))
            with db_engine.begin() as conn:
                result = [
                    load(conn, h)[0]
                    for h in conn.scalars(select(Project.data).order_by(Project.id))
                ]
            db_engine.dispose()
            return result

        from backend.repository import accounts
        from backend.views import saved

        def personal_data(name):
            db_engine = create_engine(engine.url.set(database=name))
            with db_engine.begin() as conn:
                rows = [
                    conn.execute(
                        select(table).order_by(*table.primary_key.columns)
                    ).all()
                    for table in (accounts, saved)
                ]
            db_engine.dispose()
            return rows

        before = personal_data("postgres")
        if not all(before) or before != personal_data("restored"):
            raise RuntimeError("Account or saved view recovery failed")
        original = projects("postgres")
        # Simulate an installation still on revision 001 using the complete fixture set.
        run(python, "-m", "alembic", "downgrade", "001")
        run(*migrate)
        assert projects("postgres") == original
        restored = projects("restored")
        assert restored == projects("postgres")
        files = Path(folder) / "restored"
        run("docker", "cp", container + ":/tmp/files", str(files))
        count = 0
        for p in restored:
            for k, b in p["files"].items():
                assert (
                    hashlib.sha256((files / k).read_bytes()).hexdigest() == b["sha256"]
                )
                count += 1
            for r in p["reports"].values():
                for i in r["items"]:
                    assert (
                        i["data"]
                        == p["findings"][i["finding_id"]]["revisions"][
                            i["revision"] - 1
                        ]
                    )
        assert count >= 5
        print("Recovery verified:", count, "attachments")
finally:
    run("docker", "stop", container)
