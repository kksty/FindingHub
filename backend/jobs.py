"""Process one durable job per transaction. Crashes release the lock and leave it queued."""

import asyncio, logging
from pathlib import Path
from sqlalchemy import select, update
from .db import engine, now
from .repository import tables
from .storage import store
from .workflow import bundle


def process():
    jobs = tables["export_jobs"]
    blobs = tables["attachments"]
    with engine.begin() as conn:
        job = conn.execute(
            select(jobs)
            .where(jobs.c.payload["status"].as_string() == "queued")
            .limit(1)
            .with_for_update(skip_locked=True)
        ).first()
        if not job:
            return False
        data = job.payload
        files = {
            b.key: b.payload
            for b in conn.execute(
                select(blobs).where(blobs.c.project_id == job.project_id)
            )
        }
        temp = store.temporary()
        try:
            with temp:
                manifest = bundle({"files": files}, data["rows"], temp)
            store.publish(temp.name, job.key + ".zip")
            data.update(status="ready", manifest=manifest, progress=100, expires=now(1))
        except Exception:
            data.update(status="failed", error="export_failed")
        finally:
            Path(temp.name).unlink(missing_ok=True)
        conn.execute(
            update(jobs)
            .where(jobs.c.project_id == job.project_id, jobs.c.key == job.key)
            .values(payload=data)
        )
        return True


async def worker():
    while True:
        try:
            if not await asyncio.to_thread(process):
                await asyncio.sleep(0.4)
        except Exception:
            logging.error("Export worker unavailable, retrying")
            await asyncio.sleep(5)
