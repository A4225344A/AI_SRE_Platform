import asyncio
import hmac
import os
import time
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from typing import Any, Literal

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Gauge, generate_latest
from psycopg.types.json import Jsonb

from .db import REQUIRED_TABLES, create_pool
from .errors import AppError
from .models import (
    AccuracyStats,
    ApprovalCreate,
    ApprovalDecision,
    ApprovalExecutionPlan,
    ApprovalList,
    ApprovalPrLink,
    ApprovalRead,
    AskAnswer,
    AuditLogList,
    Counters,
    IncidentDetail,
    NeedYou,
    Overview,
    ScorecardLatest,
    SearchResults,
    SecretRotationAuditCreate,
    ServiceCatalogList,
    AuditLogRead,
)
from .validation import validate_action

SCORECARD_LAST_EVAL = Gauge(
    "engops_scorecard_last_eval_timestamp_seconds",
    "Unix timestamp of the last successful scorecard evaluation.",
)


async def expire_stale_approvals(pool: Any) -> None:
    async with pool.connection() as connection, connection.transaction():
        cursor = await connection.execute(
            "UPDATE approvals SET status='expired' "
            "WHERE status='pending' AND expires_at < now() "
            "RETURNING id"
        )
        for row in await cursor.fetchall():
            await connection.execute(
                "INSERT INTO audit_log (actor, verb, object, after) "
                "VALUES (%s, %s, %s, %s)",
                ("system", "approval.expire", str(row["id"]), Jsonb({"status": "expired"})),
            )


async def expiry_loop(pool: Any) -> None:
    while True:
        with suppress(Exception):
            await expire_stale_approvals(pool)
        await asyncio.sleep(120)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with create_pool() as pool:
        app.state.db_pool = pool
        task = asyncio.create_task(expiry_loop(pool))
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(title="EngOps API", version="0.1.0", lifespan=lifespan)


ORIGIN_VERIFY_HEADER = "x-engops-origin-verify"


def bearer_token_matches(authorization: str | None, expected: str | None) -> bool:
    if not expected:
        return False
    scheme, _, supplied = (authorization or "").partition(" ")
    return scheme.lower() == "bearer" and hmac.compare_digest(supplied, expected)


def api_boundary_authorized(origin_header: str | None, authorization: str | None) -> bool:
    expected_origin = os.environ.get("ENGOPS_API_ORIGIN_VERIFY_TOKEN")
    if not expected_origin:
        return True
    if origin_header and hmac.compare_digest(origin_header, expected_origin):
        return True
    return bearer_token_matches(authorization, os.environ.get("ENGOPS_API_TOKEN"))


@app.middleware("http")
async def enforce_api_origin_boundary(request: Request, call_next: Any) -> Response:
    is_api_request = request.url.path == "/api" or request.url.path.startswith("/api/")
    is_authorized = api_boundary_authorized(
        request.headers.get(ORIGIN_VERIFY_HEADER),
        request.headers.get("authorization"),
    )
    if is_api_request and not is_authorized:
        return JSONResponse(status_code=status.HTTP_403_FORBIDDEN, content={"detail": "forbidden"})
    return await call_next(request)


def pool_from_request(request: Request) -> Any:
    return request.app.state.db_pool


def require_machine_token(authorization: str | None = Header(default=None)) -> None:
    expected = os.environ.get("ENGOPS_API_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="ENGOPS_API_TOKEN 尚未設定")
    if not bearer_token_matches(authorization, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未授權")


def require_decision_token(authorization: str | None = Header(default=None)) -> None:
    expected = os.environ.get("ENGOPS_DECISION_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="ENGOPS_DECISION_TOKEN not configured")
    if not bearer_token_matches(authorization, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="unauthorized")


@app.get("/healthz")
async def healthz() -> dict[str, bool]:
    return {"ok": True}


@app.get("/readyz")
async def readyz(request: Request) -> dict[str, Any]:
    pool = pool_from_request(request)
    names = [f"public.{name}" for name in REQUIRED_TABLES]
    try:
        async with pool.connection() as connection:
            cursor = await connection.execute(
                "SELECT name, to_regclass(name) AS oid "
                "FROM unnest(%s::text[]) AS required(name)",
                (names,),
            )
            rows = await cursor.fetchall()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="資料庫尚未可用") from exc
    missing = [row["name"] for row in rows if row["oid"] is None]
    if missing:
        raise HTTPException(status_code=503, detail=f"必要資料表尚未就緒: {', '.join(missing)}")
    return {"ok": True, "required_tables": list(REQUIRED_TABLES)}


@app.get("/metrics", include_in_schema=False)
async def metrics(request: Request) -> Response:
    pool = pool_from_request(request)
    try:
        async with pool.connection() as connection:
            cursor = await connection.execute(
                "SELECT extract(epoch FROM max(evaluated_at)) AS last_eval "
                "FROM scorecard_results"
            )
            row = await cursor.fetchone()
        SCORECARD_LAST_EVAL.set(float(row["last_eval"]) if row and row["last_eval"] else 0)
    except Exception:
        SCORECARD_LAST_EVAL.set(0)
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


async def prometheus_l0_estimate(pool: Any, window_hours: int) -> int:
    prom_url = os.environ.get("PROM_URL")
    if not prom_url:
        return 0
    async with pool.connection() as connection:
        cursor = await connection.execute("SELECT service FROM service_catalog ORDER BY service")
        services = [row["service"] for row in await cursor.fetchall()]
        cursor = await connection.execute(
            "SELECT count(*) AS n FROM incidents i JOIN service_catalog c ON c.service=i.service "
            "WHERE i.created_at >= now() - (%s || ' hours')::interval",
            (window_hours,),
        )
        catalog_alerts = (await cursor.fetchone())["n"]
    if not services:
        return 0
    # PromQL labels are escaped before interpolation; service names come from the catalog.
    regex = "|".join(service.replace("\\", "\\\\").replace(".", "\\.") for service in services)
    query = (
        'sum(increase(kube_pod_container_status_restarts_total{namespace="default",'
        f'pod=~"({regex})-.*"}}[{window_hours}h]))'
    )
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get(f"{prom_url.rstrip('/')}/api/v1/query", params={"query": query})
            response.raise_for_status()
            results = response.json().get("data", {}).get("result", [])
            restarts = float(results[0]["value"][1]) if results else 0
            return max(0, round(restarts) - int(catalog_alerts))
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        return 0


async def prometheus_scrape_status(services: list[str]) -> dict[str, bool | None]:
    """Whether Prometheus currently has a scrape target for each service's Service
    object (see apps/servicemonitor.yaml, which relabels the target's `service` label
    to the k8s Service name).

    True: at least one target reports up==1 (being scraped successfully).
    False: at least one target exists for the service but none report up==1
      (registered but the scrape itself is failing).
    None: no target found at all -- PROM_URL isn't configured, the query failed, or
      nothing is scraping this service yet. We don't guess pass/fail when we don't know.
    """
    status: dict[str, bool | None] = {service: None for service in services}
    prom_url = os.environ.get("PROM_URL")
    if not prom_url or not services:
        return status
    regex = "|".join(service.replace("\\", "\\\\").replace(".", "\\.") for service in services)
    query = f'up{{namespace="default",service=~"({regex})"}}'
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get(f"{prom_url.rstrip('/')}/api/v1/query", params={"query": query})
            response.raise_for_status()
            results = response.json().get("data", {}).get("result", [])
    except (httpx.HTTPError, ValueError, KeyError):
        return status
    for sample in results:
        service = sample.get("metric", {}).get("service")
        if service not in status:
            continue
        if sample["value"][1] == "1":
            status[service] = True
        elif status[service] is None:
            status[service] = False
    return status


async def overview_data(pool: Any, window_hours: int = 24) -> dict[str, Any]:
    async with pool.connection() as connection:
        cursor = await connection.execute(
            """WITH recent_incidents AS (
                 SELECT id, status FROM incidents WHERE created_at >= now() - (%s || ' hours')::interval
               ), diagnosed AS (
                 SELECT count(DISTINCT s.incident_id) AS n FROM incident_steps s
                 JOIN recent_incidents i ON i.id=s.incident_id WHERE s.step='judged'
               ), rem AS (
                 SELECT count(*) FILTER (WHERE action IN ('restart','scale')) AS auto_remediated,
                   count(*) FILTER (WHERE action='notify_only') AS notify_only,
                   count(*) FILTER (WHERE action IN ('restart','scale') AND verified IS TRUE) AS verified,
                   count(*) FILTER (WHERE action IN ('restart','scale') AND verified IS FALSE) AS verify_failed
                 FROM remediation_log WHERE created_at >= now() - (%s || ' hours')::interval
               )
               SELECT (SELECT count(*) FROM recent_incidents) AS alerts,
                 (SELECT n FROM diagnosed) AS ai_diagnosed, rem.auto_remediated, rem.notify_only,
                 rem.verified, rem.verify_failed,
                 (SELECT count(*) FROM recent_incidents WHERE status='skipped_cooldown') AS skipped_cooldown
               FROM rem""",
            (window_hours, window_hours),
        )
        counters_row = await cursor.fetchone()
        cursor = await connection.execute(
            """SELECT ap.id, ap.kind, ap.service, ap.action,
                 greatest(0, extract(epoch FROM (now()-ap.requested_at)))::int AS waiting_seconds,
                 CASE WHEN ap.kind='policy_change' THEN '/approvals'
                      ELSE '/incidents/' || ap.incident_id END AS href,
                 c.owner_team, c.owner_email
               FROM approvals ap
               LEFT JOIN service_catalog c ON c.service = ap.service
               WHERE ap.status='pending' AND ap.expires_at >= now()
               ORDER BY ap.requested_at"""
        )
        approval_needs = await cursor.fetchall()
        cursor = await connection.execute(
            """SELECT i.id, i.service, i.status, i.alertname,
                 greatest(0, extract(epoch FROM (now()-COALESCE(i.started_at,i.created_at))))::int AS waiting_seconds,
                 c.owner_team, c.owner_email
               FROM incidents i
               LEFT JOIN service_catalog c ON c.service = i.service
               WHERE i.status='running' AND now()-COALESCE(i.started_at,i.created_at) > interval '5 minutes'
               ORDER BY i.created_at DESC"""
        )
        stale_incidents = await cursor.fetchall()
        cursor = await connection.execute(
            """SELECT DISTINCT i.service FROM incidents i
               LEFT JOIN service_catalog c ON c.service=i.service
               WHERE c.service IS NULL AND i.created_at >= now() - (%s || ' hours')::interval""",
            (window_hours,),
        )
        catalog_gaps = await cursor.fetchall()
        cursor = await connection.execute(
            """SELECT id, service, alertname, status, COALESCE(started_at,created_at) AS started_at
               FROM incidents ORDER BY created_at DESC LIMIT 10"""
        )
        recent = await cursor.fetchall()

    needs = [NeedYou(**row) for row in approval_needs]
    needs.extend(
        NeedYou(id=row["id"], kind="timeline_stale", service=row["service"], action=None,
                waiting_seconds=row["waiting_seconds"], href=f"/incidents/{row['id']}",
                owner_team=row["owner_team"], owner_email=row["owner_email"])
        for row in stale_incidents
    )
    needs.extend(
        NeedYou(id=None, kind="catalog_gap", service=row["service"], action=None,
                waiting_seconds=None, href=None)
        for row in catalog_gaps
    )
    counters = Counters(l0_absorbed=await prometheus_l0_estimate(pool, window_hours), **counters_row)
    return {
        "counters_computed_at": datetime.now(timezone.utc),
        "window_hours": window_hours,
        "counters": counters,
        "needs_you": needs,
        "recent": [dict(row) for row in recent],
    }


@app.get("/api/v1/overview", response_model=Overview)
async def overview(
    window_hours: int = Query(24, ge=1, le=168),
    pool: Any = Depends(pool_from_request),
) -> Overview:
    return Overview(**await overview_data(pool, window_hours))


async def search_data(query: str, pool: Any, limit: int = 8) -> dict[str, Any]:
    term = query.strip()
    if len(term) < 2:
        return {"query": term, "services": [], "incidents": []}
    like = f"%{term}%"
    async with pool.connection() as connection:
        cursor = await connection.execute(
            """SELECT service, display_name, owner_team, owner_email
               FROM service_catalog
               WHERE service ILIKE %s OR display_name ILIKE %s
                  OR owner_team ILIKE %s OR owner_email ILIKE %s
               ORDER BY service LIMIT %s""",
            (like, like, like, like, limit),
        )
        services = await cursor.fetchall()
        cursor = await connection.execute(
            """SELECT id, service, alertname, status, COALESCE(started_at, created_at) AS started_at
               FROM incidents
               WHERE service ILIKE %s OR alertname ILIKE %s
               ORDER BY created_at DESC LIMIT %s""",
            (like, like, limit),
        )
        incidents = await cursor.fetchall()
    return {
        "query": term,
        "services": [dict(row) for row in services],
        "incidents": [dict(row) for row in incidents],
    }


@app.get("/api/v1/search", response_model=SearchResults)
async def search(
    q: str = Query("", max_length=200),
    pool: Any = Depends(pool_from_request),
) -> SearchResults:
    return SearchResults(**await search_data(q, pool))


async def service_catalog_data(pool: Any) -> dict[str, Any]:
    async with pool.connection() as connection:
        cursor = await connection.execute(
            """SELECT service, display_name, owner_team, owner_email, escalation_email,
                 tier, auto_remediate, runbook_url, last_deploy_at,
                 log_query_url_template, depends_on
               FROM service_catalog
               ORDER BY service"""
        )
        rows = await cursor.fetchall()
    services = []
    for row in rows:
        entry = dict(row)
        template = entry.pop("log_query_url_template")
        entry["log_url"] = template.replace("%s", entry["service"]) if template else None
        services.append(entry)
    return {"services": services}


@app.get("/api/v1/service-catalog", response_model=ServiceCatalogList)
async def service_catalog(pool: Any = Depends(pool_from_request)) -> ServiceCatalogList:
    return ServiceCatalogList(**await service_catalog_data(pool))


async def accuracy_data(service: str, pool: Any) -> dict[str, Any]:
    async with pool.connection() as connection:
        cursor = await connection.execute(
            """SELECT outcome, count(*) AS n FROM incidents
               WHERE service = %s AND outcome IN ('verified', 'failed', 'notify_only')
               GROUP BY outcome""",
            (service,),
        )
        rows = await cursor.fetchall()
    counts = {row["outcome"]: row["n"] for row in rows}
    verified = counts.get("verified", 0)
    failed = counts.get("failed", 0)
    notify_only = counts.get("notify_only", 0)
    attempts = verified + failed
    return {
        "service": service,
        "verified": verified,
        "failed": failed,
        "notify_only": notify_only,
        "remediation_rate": round(verified / attempts, 4) if attempts > 0 else None,
    }


@app.get("/api/v1/accuracy", response_model=AccuracyStats)
async def accuracy(
    service: str = Query(..., min_length=1, max_length=63),
    pool: Any = Depends(pool_from_request),
) -> AccuracyStats:
    return AccuracyStats(**await accuracy_data(service, pool))


async def latest_scorecard_data(scorecard_id: str, pool: Any) -> dict[str, Any]:
    async with pool.connection() as connection:
        cursor = await connection.execute("SELECT id, name FROM scorecards WHERE id=%s", (scorecard_id,))
        scorecard = await cursor.fetchone()
        if scorecard is None:
            raise HTTPException(status_code=404, detail="scorecard not found")

        cursor = await connection.execute(
            """SELECT service, evaluated_at, checks, passed, total
               FROM scorecard_results
               WHERE scorecard_id=%s
                 AND evaluated_at=(SELECT max(evaluated_at) FROM scorecard_results WHERE scorecard_id=%s)
               ORDER BY service""",
            (scorecard_id, scorecard_id),
        )
        rows = await cursor.fetchall()

    services = [
        {
            "service": row["service"],
            "checks": row["checks"],
            "passed": row["passed"],
            "total": row["total"],
        }
        for row in rows
    ]
    passed = sum(row["passed"] for row in rows)
    total = sum(row["total"] for row in rows)
    return {
        "scorecard_id": scorecard["id"],
        "name": scorecard["name"],
        "evaluated_at": rows[0]["evaluated_at"] if rows else None,
        "services": services,
        "totals": {
            "passed": passed,
            "total": total,
            "percent": round((passed / total) * 100) if total else None,
        },
    }


@app.get("/api/v1/scorecards/{scorecard_id}/latest", response_model=ScorecardLatest)
async def latest_scorecard(scorecard_id: str, pool: Any = Depends(pool_from_request)) -> ScorecardLatest:
    return ScorecardLatest(**await latest_scorecard_data(scorecard_id, pool))


async def approval_list_data(approval_status: str, pool: Any, limit: int = 50) -> dict[str, Any]:
    allowed_statuses = {"pending", "approved", "rejected", "expired", "all"}
    if approval_status not in allowed_statuses:
        raise HTTPException(status_code=400, detail="unsupported approval status")

    async with pool.connection() as connection:
        cursor = await connection.execute(
            """SELECT id, kind, service, action, payload, incident_id, trace_id, status,
                    pr_number, pr_url, base_commit_sha, requested_by, requested_at, expires_at,
                    decided_by, decided_at, decision_note,
                    greatest(0, extract(epoch FROM (now()-requested_at)))::int AS waiting_seconds
               FROM approvals
               WHERE (%s='all' OR status=%s)
                 AND (%s!='pending' OR expires_at >= now())
               ORDER BY requested_at DESC
               LIMIT %s""",
            (approval_status, approval_status, approval_status, limit),
        )
        rows = await cursor.fetchall()
    return {"status": approval_status, "approvals": [dict(row) for row in rows]}


@app.get("/api/v1/approvals", response_model=ApprovalList)
async def list_approvals(
    approval_status: Literal["pending", "approved", "rejected", "expired", "all"] = Query("pending", alias="status"),
    limit: int = Query(50, ge=1, le=100),
    pool: Any = Depends(pool_from_request),
) -> ApprovalList:
    return ApprovalList(**await approval_list_data(approval_status, pool, limit))


def approval_audit_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    snapshot = dict(row)
    for key, value in list(snapshot.items()):
        if isinstance(value, datetime):
            snapshot[key] = value.isoformat()
    return snapshot


async def decide_approval_data(approval_id: int, decision: ApprovalDecision, pool: Any) -> dict[str, Any]:
    verb = "approval.approve" if decision.decision == "approved" else "approval.reject"
    async with pool.connection() as connection, connection.transaction():
        cursor = await connection.execute(
            """SELECT id, kind, service, action, payload, incident_id, trace_id, status,
                    pr_number, pr_url, base_commit_sha, requested_by, requested_at, expires_at,
                    decided_by, decided_at, decision_note,
                    greatest(0, extract(epoch FROM (now()-requested_at)))::int AS waiting_seconds
               FROM approvals WHERE id=%s
               FOR UPDATE""",
            (approval_id,),
        )
        before = await cursor.fetchone()
        if before is None:
            raise HTTPException(status_code=404, detail="approval not found")
        if before["status"] != "pending":
            raise HTTPException(status_code=409, detail="approval is already decided")
        if before["expires_at"] < datetime.now(timezone.utc):
            raise HTTPException(status_code=409, detail="approval is expired")

        cursor = await connection.execute(
            """UPDATE approvals
               SET status=%s,
                   decided_by=%s,
                   decided_at=now(),
                   decision_note=%s,
                   base_commit_sha=COALESCE(%s, base_commit_sha)
               WHERE id=%s
               RETURNING id, kind, service, action, payload, incident_id, trace_id, status,
                         pr_number, pr_url, base_commit_sha, requested_by, requested_at, expires_at,
                         decided_by, decided_at, decision_note,
                         greatest(0, extract(epoch FROM (now()-requested_at)))::int AS waiting_seconds""",
            (
                decision.decision,
                decision.decided_by,
                decision.decision_note,
                decision.base_commit_sha,
                approval_id,
            ),
        )
        after = await cursor.fetchone()
        await connection.execute(
            "INSERT INTO audit_log (actor, verb, object, before, after, trace_id) VALUES (%s,%s,%s,%s,%s,%s)",
            (
                decision.decided_by,
                verb,
                str(approval_id),
                Jsonb(approval_audit_snapshot(before)),
                Jsonb(approval_audit_snapshot(after)),
                after["trace_id"],
            ),
        )
    return dict(after)


@app.post(
    "/api/v1/approvals/{approval_id}/decision",
    response_model=ApprovalRead,
    dependencies=[Depends(require_decision_token)],
)
async def decide_approval(
    approval_id: int,
    decision: ApprovalDecision,
    pool: Any = Depends(pool_from_request),
) -> ApprovalRead:
    return ApprovalRead(**await decide_approval_data(approval_id, decision, pool))


async def link_approval_pr_data(approval_id: int, link: ApprovalPrLink, pool: Any) -> dict[str, Any]:
    async with pool.connection() as connection, connection.transaction():
        cursor = await connection.execute(
            """SELECT id, kind, service, action, payload, incident_id, trace_id, status,
                    pr_number, pr_url, base_commit_sha, requested_by, requested_at, expires_at,
                    decided_by, decided_at, decision_note,
                    greatest(0, extract(epoch FROM (now()-requested_at)))::int AS waiting_seconds
               FROM approvals WHERE id=%s
               FOR UPDATE""",
            (approval_id,),
        )
        before = await cursor.fetchone()
        if before is None:
            raise HTTPException(status_code=404, detail="approval not found")
        if before["status"] != "approved":
            raise HTTPException(status_code=409, detail="approval is not approved yet")

        cursor = await connection.execute(
            """UPDATE approvals
               SET pr_number=%s,
                   pr_url=%s
               WHERE id=%s
               RETURNING id, kind, service, action, payload, incident_id, trace_id, status,
                         pr_number, pr_url, base_commit_sha, requested_by, requested_at, expires_at,
                         decided_by, decided_at, decision_note,
                         greatest(0, extract(epoch FROM (now()-requested_at)))::int AS waiting_seconds""",
            (link.pr_number, link.pr_url, approval_id),
        )
        after = await cursor.fetchone()
        await connection.execute(
            "INSERT INTO audit_log (actor, verb, object, before, after, trace_id) VALUES (%s,%s,%s,%s,%s,%s)",
            (
                link.linked_by,
                "approval.link_pr",
                str(approval_id),
                Jsonb(approval_audit_snapshot(before)),
                Jsonb(approval_audit_snapshot(after)),
                after["trace_id"],
            ),
        )
    return dict(after)


@app.post(
    "/api/v1/approvals/{approval_id}/link-pr",
    response_model=ApprovalRead,
    dependencies=[Depends(require_decision_token)],
)
async def link_approval_pr(
    approval_id: int,
    link: ApprovalPrLink,
    pool: Any = Depends(pool_from_request),
) -> ApprovalRead:
    return ApprovalRead(**await link_approval_pr_data(approval_id, link, pool))


def build_approval_execution_plan(row: dict[str, Any]) -> dict[str, Any]:
    payload = row["payload"] or {}
    try:
        validate_action(row["kind"], row["action"], payload)
    except AppError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    sink_type = payload.get("sink_type")
    params = payload.get("connection_params") or {}
    destination = ", ".join(f"{key}={value}" for key, value in sorted(params.items())) or "default destination"
    return {
        "approval_id": row["id"],
        "kind": row["kind"],
        "action": row["action"],
        "status": row["status"],
        "summary": f"Preview policy_change/log_sink to {sink_type} ({destination}).",
        "preconditions": [
            "approval status must still be pending",
            "operator must use the internal decision endpoint with ENGOPS_DECISION_TOKEN",
            "CloudFront public entry remains read-only and must not allow POST mutation",
        ],
        "steps": [
            {
                "order": 1,
                "name": "Create GitOps change",
                "command": None,
                "expected_result": "A pull request changes only the log sink manifest or configuration.",
            },
            {
                "order": 2,
                "name": "Review bounded diff",
                "command": None,
                "expected_result": "Reviewer confirms the diff is limited to the approved log sink target.",
            },
            {
                "order": 3,
                "name": "Merge and sync",
                "command": "argocd app sync platform-apps",
                "expected_result": "ArgoCD applies the merged GitOps state.",
            },
            {
                "order": 4,
                "name": "Verify log route",
                "command": None,
                "expected_result": "otel-collector and ai-agent stay ready and logs arrive at the approved sink.",
            },
        ],
        "retry_limit": 2,
        "rollback": "Revert the GitOps commit or PR, sync platform-apps, and record the rollback in audit_log.",
        "requires_human_decision": True,
        "mutation_enabled": False,
    }


async def approval_execution_plan_data(approval_id: int, pool: Any) -> dict[str, Any]:
    async with pool.connection() as connection:
        cursor = await connection.execute(
            """SELECT id, kind, service, action, payload, status
               FROM approvals
               WHERE id=%s""",
            (approval_id,),
        )
        row = await cursor.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="approval not found")
    return build_approval_execution_plan(dict(row))


@app.get("/api/v1/approvals/{approval_id}/execution-plan", response_model=ApprovalExecutionPlan)
async def approval_execution_plan(
    approval_id: int,
    pool: Any = Depends(pool_from_request),
) -> ApprovalExecutionPlan:
    return ApprovalExecutionPlan(**await approval_execution_plan_data(approval_id, pool))


async def record_secret_rotation_audit_data(payload: SecretRotationAuditCreate, pool: Any) -> dict[str, Any]:
    object_name = f"{payload.secret_ref}/{payload.key}"
    after = {
        "sha256": payload.sha256,
        "secret_ref": payload.secret_ref,
        "key": payload.key,
        "storage": payload.storage,
        "purpose": payload.purpose,
    }
    async with pool.connection() as connection, connection.transaction():
        cursor = await connection.execute(
            """INSERT INTO audit_log (actor, verb, object, after)
               VALUES (%s, %s, %s, %s)
               RETURNING id, at, actor, verb, object, after""",
            (payload.actor, "secret.rotate", object_name, Jsonb(after)),
        )
        row = await cursor.fetchone()
    return dict(row)


@app.post(
    "/api/v1/audit-log/secret-rotation",
    response_model=AuditLogRead,
    dependencies=[Depends(require_decision_token)],
    status_code=201,
)
async def record_secret_rotation_audit(
    payload: SecretRotationAuditCreate,
    pool: Any = Depends(pool_from_request),
) -> AuditLogRead:
    return AuditLogRead(**await record_secret_rotation_audit_data(payload, pool))


async def audit_log_list_data(pool: Any, limit: int = 50, verb: str | None = None) -> dict[str, Any]:
    async with pool.connection() as connection:
        cursor = await connection.execute(
            """SELECT id, at, actor, verb, object, before, after, trace_id
               FROM audit_log
               WHERE (%s::text IS NULL OR verb=%s)
               ORDER BY at DESC
               LIMIT %s""",
            (verb, verb, limit),
        )
        rows = await cursor.fetchall()
    return {"audit_log": [dict(row) for row in rows]}


@app.get("/api/v1/audit-log", response_model=AuditLogList)
async def list_audit_log(
    limit: int = Query(50, ge=1, le=100),
    verb: str | None = Query(default=None, min_length=1, max_length=120),
    pool: Any = Depends(pool_from_request),
) -> AuditLogList:
    return AuditLogList(**await audit_log_list_data(pool, limit, verb))


async def incident_detail_data(incident_id: int, pool: Any) -> dict[str, Any]:
    async with pool.connection() as connection:
        cursor = await connection.execute(
            """SELECT i.id, i.service, COALESCE(i.started_at,i.created_at) AS started_at,
                 COALESCE((SELECT max(at) FROM incident_steps WHERE incident_id=i.id),
                          i.started_at, i.created_at) AS latest_at,
                 i.status, c.log_query_url_template,
                 c.owner_team, c.owner_email, c.escalation_email
               FROM incidents i LEFT JOIN service_catalog c ON c.service=i.service WHERE i.id=%s""",
            (incident_id,),
        )
        incident = await cursor.fetchone()
        if incident is None:
            raise HTTPException(status_code=404, detail="事故不存在")
        cursor = await connection.execute(
            "SELECT at, step, detail FROM incident_steps WHERE incident_id=%s ORDER BY at",
            (incident_id,),
        )
        timeline = await cursor.fetchall()
    template = incident["log_query_url_template"]
    return {
        "id": incident["id"], "service": incident["service"], "started_at": incident["started_at"],
        "timeline": timeline,
        "timeline_stale": incident["status"] == "running" and (time.time() - incident["latest_at"].timestamp() > 300),
        "agent_log_url": template.replace("%s", incident["service"]) if template else None,
        "owner_team": incident["owner_team"],
        "owner_email": incident["owner_email"],
        "escalation_email": incident["escalation_email"],
    }


@app.get("/api/v1/incidents/{incident_id}", response_model=IncidentDetail)
async def incident_detail(incident_id: int, pool: Any = Depends(pool_from_request)) -> IncidentDetail:
    return IncidentDetail(**await incident_detail_data(incident_id, pool))


AI_AGENT_URL = os.environ.get("AI_AGENT_URL", "http://ai-agent:8080")


async def ask_incident_data(incident_id: int, question: str) -> dict[str, Any]:
    """Forwards to the ai-agent read-only incident Q&A endpoint. engops-api itself
    never calls an LLM -- it only handles auth forwarding and error mapping here;
    the LLM call and access to incident records both stay inside ai-agent."""
    ask_token = os.environ.get("ASK_TOKEN")
    if not ask_token:
        raise HTTPException(status_code=503, detail="ASK_TOKEN 尚未設定")
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{AI_AGENT_URL}/incidents/{incident_id}/ask",
                params={"question": question},
                headers={"Authorization": f"Bearer {ask_token}"},
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="ai-agent unreachable") from exc
    if response.status_code == 404:
        raise HTTPException(status_code=404, detail="事故不存在")
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail="ai-agent ask failed")
    return response.json()


# Deliberately GET rather than POST: CloudFront only allows GET/HEAD/OPTIONS
# on /api/* (see the main design doc, sections 6.7/12); POST would be
# rejected with a native 403 at the CloudFront edge before ever reaching
# this API.
@app.get("/api/v1/incidents/{incident_id}/ask", response_model=AskAnswer)
async def ask_incident(incident_id: int, question: str = Query(..., min_length=1, max_length=500)) -> AskAnswer:
    return AskAnswer(**await ask_incident_data(incident_id, question))


@app.post("/api/v1/approvals", status_code=201)
async def create_approval(payload: ApprovalCreate, pool: Any = Depends(pool_from_request)) -> dict[str, Any]:
    try:
        validate_action(payload.kind, payload.action, payload.payload.model_dump())
        async with pool.connection() as connection, connection.transaction():
            cursor = await connection.execute(
                """INSERT INTO approvals (kind, action, payload, requested_by)
                   VALUES (%s,%s,%s,%s) RETURNING id, kind, action, payload, status, requested_at, expires_at""",
                (payload.kind, payload.action, Jsonb(payload.payload.model_dump()), payload.requested_by),
            )
            row = await cursor.fetchone()
            await connection.execute(
                "INSERT INTO audit_log (actor,verb,object,after) VALUES (%s,%s,%s,%s)",
                (
                    payload.requested_by,
                    "approval.create",
                    str(row["id"]),
                    Jsonb({"kind": row["kind"], "action": row["action"], "status": row["status"]}),
                ),
            )
    except AppError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        if "approvals_dedup" in str(exc):
            raise HTTPException(status_code=409, detail="同類型提議已有待處理項目") from exc
        raise
    return dict(row)


@app.post("/api/v1/scorecards/{scorecard_id}/evaluate", dependencies=[Depends(require_machine_token)])
async def evaluate_scorecard(scorecard_id: str, pool: Any = Depends(pool_from_request)) -> dict[str, Any]:
    async with pool.connection() as connection, connection.transaction():
        cursor = await connection.execute("SELECT id FROM scorecards WHERE id=%s", (scorecard_id,))
        if await cursor.fetchone() is None:
            raise HTTPException(status_code=404, detail="計分卡不存在")
        cursor = await connection.execute("SELECT service FROM service_catalog ORDER BY service")
        services = await cursor.fetchall()
        scrape_status = await prometheus_scrape_status([row["service"] for row in services])
        evaluated_at = datetime.now(timezone.utc)
        for service in services:
            # catalog_entry is definitionally true here: this loop only ever sees
            # services that already have a service_catalog row.
            checks = {"catalog_entry": True, "metrics_scraped": scrape_status[service["service"]]}
            passed = sum(1 for value in checks.values() if value is True)
            await connection.execute(
                """INSERT INTO scorecard_results (scorecard_id,service,evaluated_at,checks,passed,total)
                   VALUES (%s,%s,%s,%s,%s,%s)""",
                (scorecard_id, service["service"], evaluated_at, Jsonb(checks), passed, len(checks)),
            )
    SCORECARD_LAST_EVAL.set(evaluated_at.timestamp())
    return {"scorecard_id": scorecard_id, "evaluated_at": evaluated_at, "services": len(services)}
