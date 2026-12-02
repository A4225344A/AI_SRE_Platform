"""Prom support for incident diagnosis."""
from .clients import autoscaling_v2
from .config import NAMESPACE, PGHOST, PROM_URL
from .telemetry import log
from kubernetes.client.rest import ApiException
import json
import requests


NODE_QUERIES = {
    "cpu_pct":       '100 - (avg(rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)',
    "steal_pct":     'avg(rate(node_cpu_seconds_total{mode="steal"}[5m])) * 100',
    "mem_avail_pct": '100 * avg(node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)',
    "load5":         'avg(node_load5)',
}


def promql_scalar(q):
    """Single scalar PromQL query; returns None on failure instead of raising --
    node/dependency health is supplementary evidence, and failing to fetch it
    should not fail the whole diagnosis."""
    try:
        r = requests.get(f"{PROM_URL}/api/v1/query",
                         params={"query": q}, timeout=8)
        r.raise_for_status()
        res = r.json().get("data", {}).get("result", [])
        return round(float(res[0]["value"][1]), 1) if res else None
    except Exception:
        return None


def query_node_health():
    """Collect node signals to distinguish application failures from resource pressure."""
    vals = {k: promql_scalar(q) for k, q in NODE_QUERIES.items()}
    lines = [f"{k}={v}" for k, v in vals.items() if v is not None]
    if vals.get("steal_pct") and vals["steal_pct"] > 10:
        lines.append("警告:steal time 偏高,節點可能被 hypervisor 節流,"
                     "此時加機器或重啟通常無效")
    return " | ".join(lines) or "(節點指標讀取失敗)"


def query_dependency_health(deps):
    """Query only catalogued dependencies so unrelated failures do not enter the prompt."""
    if not deps:
        return "(此服務在目錄中沒有登記外部相依)"
    out = []
    for d in deps:
        # Managed RDS has no local Pod; absence of postgres-* Pods is not a failure.
        if d == "postgres" and PGHOST != "postgres":
            ready = "managed-rds(n/a)"
        else:
            ready = promql_scalar(
                f'count(kube_pod_status_ready{{namespace="{NAMESPACE}",'
                f'condition="true",pod=~"{d}-.*"}} == 1)')
        extra = ""
        if d == "postgres":
            # Use wait_event_type=Lock: pg_locks_count has no granted label.
            lock_waiters = promql_scalar('sum(pg_stat_activity_count{wait_event_type="Lock"})')
            conns = promql_scalar('sum(pg_stat_activity_count)')
            longtx = promql_scalar('max(pg_stat_activity_max_tx_duration)')
            extra = f" lock_waiters={lock_waiters} conns={conns} longest_tx_sec={longtx}"
        out.append(f"{d}: ready={ready}{extra}")
    return " | ".join(out) or "(無相依資訊)"


def query_hpa_status(service):
    try:
        hpa = autoscaling_v2.read_namespaced_horizontal_pod_autoscaler(
            service, NAMESPACE)
    except ApiException as exc:
        if exc.status == 404:
            return f"{service}: hpa=none"
        return f"{service}: hpa_error={exc.status}"
    except Exception as exc:
        log.warning("HPA status query failed for %s: %s", service, exc)
        return f"{service}: hpa_error={type(exc).__name__}"

    status = hpa.status
    spec = hpa.spec
    conditions = []
    for cond in status.conditions or []:
        conditions.append(
            f"{cond.type}={cond.status}"
            + (f"({cond.reason})" if cond.reason else "")
        )

    metrics = []
    for metric in status.current_metrics or []:
        if metric.type == "Resource" and metric.resource:
            current = metric.resource.current
            value = current.average_utilization
            if value is None and current.average_value:
                value = current.average_value
            metrics.append(f"{metric.resource.name}={value}")

    return (
        f"{service}: hpa=current={status.current_replicas} "
        f"desired={status.desired_replicas} min={spec.min_replicas} "
        f"max={spec.max_replicas} metrics={','.join(map(str, metrics)) or 'none'} "
        f"conditions={','.join(conditions) or 'none'}"
    )


def build_log_query_url(template, service):
    """URL-encode service names so special characters cannot change query structure."""
    if not template:
        return None
    from urllib.parse import quote
    return template % quote(service)


def still_firing(alertname, alert_service):
    """Match the original alert service label, not the resolved Deployment or just the alert name."""
    q = (
        'ALERTS{alertname=' + json.dumps(alertname) +
        ',alertstate="firing",service=' + json.dumps(alert_service) + '}'
    )
    try:
        r = requests.get(f"{PROM_URL}/api/v1/query",
                         params={"query": q}, timeout=10)
        r.raise_for_status()
        return bool(r.json().get("data", {}).get("result", []))
    except Exception as exc:
        log.warning("still_firing check failed: %s", exc)
        return False          # If we can't check, don't act -- fail closed
