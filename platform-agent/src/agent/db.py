"""Db support for incident diagnosis."""
from .config import ALERT_EMAIL, CIRCUIT_WINDOW_MIN, COOLDOWN_MIN, EMBED_MODEL_VERSION, MAX_REMEDIATIONS, PGHOST, PGPASSWORD
from .telemetry import log
from contextlib import closing
from pgvector.psycopg2 import register_vector
import json
import psycopg2


def db():
    """Use closing(db()): a psycopg2 connection context commits or rolls back but does not close."""
    conn = psycopg2.connect(
        host=PGHOST, user="postgres", password=PGPASSWORD, dbname="postgres",
        connect_timeout=10,
    )
    register_vector(conn)
    # HNSW must scan iteratively: filtering a fixed candidate set can return too few matches.
    with conn.cursor() as cur:
        cur.execute("SET hnsw.iterative_scan = 'relaxed_order'")
        cur.execute("SET hnsw.max_scan_tuples = 20000")
        cur.execute("SET hnsw.ef_search = 60")
    conn.commit()
    return conn


DEFAULT_META = {"owner_email": ALERT_EMAIL, "escalation_email": None, "tier": 0,
                "auto_remediate": False, "runbook_url": None, "last_deploy_at": None,
                "log_query_url_template": None, "depends_on": []}


def lookup_service(service):
    """Unknown services receive a policy that forbids automatic remediation."""
    with closing(db()) as conn, conn, conn.cursor() as cur:
        cur.execute(
            "SELECT owner_email, escalation_email, tier, auto_remediate, "
            "       runbook_url, last_deploy_at, log_query_url_template, depends_on "
            "FROM service_catalog WHERE service = %s", (service,))
        row = cur.fetchone()
    if not row:
        log.warning("service %s not in catalog; defaulting to notify_only", service)
        return dict(DEFAULT_META)
    keys = ("owner_email", "escalation_email", "tier", "auto_remediate",
            "runbook_url", "last_deploy_at", "log_query_url_template", "depends_on")
    return dict(zip(keys, row))


def in_cooldown(alertname, service):
    """Same alert + same service: remediate at most once per COOLDOWN_MIN minutes."""
    with closing(db()) as conn, conn, conn.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM remediation_log "
            "WHERE alertname = %s AND service = %s "
            "AND created_at > now() - (%s || ' minutes')::interval LIMIT 1",
            (alertname, service, COOLDOWN_MIN),
        )
        return cur.fetchone() is not None


def circuit_open():
    """Cap remediation across the cluster, including failures shared by multiple services."""
    with closing(db()) as conn, conn, conn.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM remediation_log "
            "WHERE action <> 'notify_only' "
            "AND created_at > now() - (%s || ' minutes')::interval",
            (CIRCUIT_WINDOW_MIN,),
        )
        n = cur.fetchone()[0]
    if n >= MAX_REMEDIATIONS:
        log.warning("circuit breaker OPEN: %d remediations in %d min",
                    n, CIRCUIT_WINDOW_MIN)
        return True
    return False


def log_remediation(alertname, act, verified, trace_id, incident_id=None):
    with closing(db()) as conn, conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO remediation_log "
            "(alertname, service, action, reason, verified, trace_id, incident_id) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (alertname, act.service, act.action, act.reason, verified,
             trace_id, incident_id),
        )


def classify_outcome(acted, ok):
    if not acted:
        return "notify_only"
    return "verified" if ok else "failed"


def open_incident(alertname, service, trace_id, started_at):
    """Create the row before diagnosis so the UI can show progress."""
    with closing(db()) as conn, conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO incidents "
            "(service, summary, resolution, alertname, trace_id, "
            " started_at, status, outcome) "
            "VALUES (%s, '', '', %s, %s, %s, 'running', 'unverified') "
            "RETURNING id",
            (service, alertname, trace_id, started_at))
        return cur.fetchone()[0]


def step(incident_id, name, detail):
    """Persist progress immediately. A missing timeline entry must not stop diagnosis."""
    if incident_id is None:
        return
    try:
        with closing(db()) as conn, conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO incident_steps (incident_id, step, detail) "
                "VALUES (%s, %s, %s)",
                (incident_id, name,
                 json.dumps(detail, ensure_ascii=False, default=str)))
    except Exception:
        log.exception("step write failed: %s/%s", incident_id, name)


def close_incident(incident_id, status="closed", outcome=None,
                   summary=None, resolution=None, vec=None):
    """Store the outcome and the embedding derived from redacted evidence."""
    sets = ["status = %s", "ended_at = now()"]
    args = [status]
    if outcome is not None:
        sets.append("outcome = %s");    args.append(outcome)
    if summary is not None:
        sets.append("summary = %s");    args.append(summary)
    if resolution is not None:
        sets.append("resolution = %s"); args.append(resolution)
    if vec is not None:
        sets.append("embedding = %s");   args.append(vec)
        sets.append("embed_model = %s"); args.append(EMBED_MODEL_VERSION)
    args.append(incident_id)
    with closing(db()) as conn, conn, conn.cursor() as cur:
        cur.execute(f"UPDATE incidents SET {', '.join(sets)} WHERE id = %s", args)
