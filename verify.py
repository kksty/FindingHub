"""Run against disposable PostgreSQL, with a second database for recovery."""

import os, subprocess, sys, tempfile, secrets, time, shutil, json, hashlib
from pathlib import Path


def run(*args, **kw):
    return subprocess.run(args, check=True, **kw)


def output(*args):
    return subprocess.check_output(args).decode().strip()


os.environ.pop("DB_PASSWORD", None)
python = sys.executable
npm = shutil.which("npm")
run(npm, "ci", cwd="frontend")
run(npm, "run", "build", cwd="frontend")
run(python, "-m", "ruff", "check", "--select", "F,E9", "backend", "migrations", "tests")
run(python, "-m", "ruff", "format", "--check", "backend", "migrations", "tests")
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
        run(*db, "pg_dump", "-U", "postgres", "-Fc", "-f", "/tmp/hub.dump", "postgres")
        run(*db, "createdb", "-U", "postgres", "restored")
        run(
            *db, "pg_restore", "-U", "postgres", "-e", "-d", "restored", "/tmp/hub.dump"
        )

        def projects(name):
            return json.loads(
                output(
                    *db,
                    "psql",
                    "-U",
                    "postgres",
                    "-At",
                    name,
                    "-c",
                    "select json_agg(data order by id) from projects",
                )
            )

        restored = projects("restored")
        assert restored == projects("postgres")
        files = Path(folder) / "restored"
        shutil.copytree(data, files)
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
