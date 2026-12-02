"""Queue support for incident diagnosis."""
from .config import MAX_ATTEMPTS, STALE_LOCK_MIN
from .db import db
from .diagnose import diagnose_group
from .telemetry import log
from contextlib import closing
import json
import time


def enqueue(group):
    """Deduplicate Alertmanager retries by group key."""
    key = group.get("groupKey") or json.dumps(
        group.get("commonLabels", {}), sort_keys=True)
    with closing(db()) as conn, conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO alert_queue (group_key, payload) VALUES (%s, %s) "
            "ON CONFLICT DO NOTHING",
            (key, json.dumps(group)),
        )


def claim_one():
    """SKIP LOCKED lets workers claim different jobs without blocking each other."""
    with closing(db()) as conn, conn, conn.cursor() as cur:
        cur.execute(
            """
            UPDATE alert_queue SET status='running', locked_at=now(),
                                   attempts = attempts + 1
            WHERE id = (
              SELECT id FROM alert_queue
              WHERE status='pending'
                 OR (status='running'
                     AND locked_at < now() - (%s || ' minutes')::interval)
              ORDER BY created_at
              FOR UPDATE SKIP LOCKED
              LIMIT 1
            )
            RETURNING id, payload, attempts
            """,
            (STALE_LOCK_MIN,),
        )
        return cur.fetchone()


def finish(job_id, ok):
    with closing(db()) as conn, conn, conn.cursor() as cur:
        cur.execute("UPDATE alert_queue SET status=%s WHERE id=%s",
                    ("done" if ok else "failed", job_id))


def queue_depth():
    with closing(db()) as conn, conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM alert_queue WHERE status='pending'")
        return cur.fetchone()[0]


def worker_loop():
    """Process one claimed job at a time; expired leases allow recovery after worker restarts."""
    while True:
        try:
            job = claim_one()
            if not job:
                time.sleep(5)
                continue
            job_id, payload, attempts = job
            if attempts > MAX_ATTEMPTS:
                log.error("job %s exceeded max attempts, marking failed", job_id)
                finish(job_id, False)
                continue
            diagnose_group(payload)
            finish(job_id, True)
        except Exception:
            log.exception("worker loop error")
            time.sleep(5)
