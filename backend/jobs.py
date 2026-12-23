"""Claim one export with a renewable lease. Restarted workers reclaim expired leases."""

import asyncio
import logging
from pathlib import Path
from sqlalchemy import select, update, and_, or_
from .db import engine, now, uid
from .repository import tables
from .storage import store
from .workflow import bundle

jobs = tables["export_jobs"]
blobs = tables["attachments"]
state = jobs.c.payload["status"].as_string()


def process():
    with engine.begin() as conn:
        job = conn.execute(
            select(jobs)
            .where(
                or_(
                    state == "queued",
                    and_(
                        state == "running",
                        jobs.c.payload["lease_until"].as_string() < now(),
                    ),
                )
            )
            .order_by(jobs.c.payload["created_at"].as_string())
            .limit(1)
            .with_for_update(skip_locked=True)
        ).first()
        if not job:
            return False
        data = job.payload
        claim = uid()
        data.update(
            status="running", progress=1, lease=claim, lease_until=now(1 / 1440)
        )
        identity = and_(jobs.c.project_id == job.project_id, jobs.c.key == job.key)
        conn.execute(update(jobs).where(identity).values(payload=data))
        files = {
            b.key: b.payload
            for b in conn.execute(
                select(blobs).where(blobs.c.project_id == job.project_id)
            )
        }
    owned = and_(identity, jobs.c.payload["lease"].as_string() == claim)

    def progress(value):
        if value - data["progress"] < 5:
            return
        data.update(progress=value, lease_until=now(1 / 1440))
        with engine.begin() as conn:
            if not conn.execute(
                update(jobs).where(owned).values(payload=data)
            ).rowcount:
                raise RuntimeError("Lost lease")

    temp = store.temporary()
    try:
        with temp:
            manifest = bundle({"files": files}, data["rows"], temp, progress)
        data.update(status="ready", manifest=manifest, progress=100, expires=now(1))
        with engine.begin() as conn:
            if conn.execute(update(jobs).where(owned).values(payload=data)).rowcount:
                store.publish(temp.name, job.key + ".zip")
    except Exception:
        data.update(status="failed", error="export_failed")
        with engine.begin() as conn:
            conn.execute(update(jobs).where(owned).values(payload=data))
    finally:
        Path(temp.name).unlink(missing_ok=True)
    return True


async def worker():
    while True:
        try:
            if not await asyncio.to_thread(process):
                await asyncio.sleep(0.4)
        except Exception:
            logging.error("Export worker unavailable, retrying")
            await asyncio.sleep(5)
