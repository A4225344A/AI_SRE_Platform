"""K8s support for incident diagnosis."""
from .clients import apps_v1, batch_v1, core_v1
from .config import NAMESPACE, VERIFY_WAIT
from .db import step
from .telemetry import log
import re
import time


def _deployment_from_pod(pod):
    for ref in pod.metadata.owner_references or []:
        if ref.kind == "ReplicaSet":
            rs = apps_v1.read_namespaced_replica_set(ref.name, NAMESPACE)
            for owner in rs.metadata.owner_references or []:
                if owner.kind == "Deployment":
                    return owner.name
    return None


def _deployment_from_pod_name(name):
    match = re.match(r"^(.+)-[a-f0-9]{9,10}-[a-z0-9]{5}$", name or "")
    if not match:
        return None
    candidate = match.group(1)
    try:
        apps_v1.read_namespaced_deployment(candidate, NAMESPACE)
        return candidate
    except Exception:
        return None


def resolve_deployment(name):
    """Resolve Pod and Service labels through owner references; unknown names retain the default policy."""
    try:
        apps_v1.read_namespaced_deployment(name, NAMESPACE)
        return name
    except Exception:
        pass

    try:
        pod = core_v1.read_namespaced_pod(name, NAMESPACE)
        dep = _deployment_from_pod(pod)
        if dep:
            return dep
    except Exception:
        pass

    dep = _deployment_from_pod_name(name)
    if dep:
        return dep

    try:
        svc = core_v1.read_namespaced_service(name, NAMESPACE)
        selector = svc.spec.selector or {}
        if selector:
            label_selector = ",".join(f"{k}={v}" for k, v in selector.items())
            pods = core_v1.list_namespaced_pod(
                NAMESPACE, label_selector=label_selector).items
            for pod in pods:
                dep = _deployment_from_pod(pod)
                if dep:
                    return dep
    except Exception as exc:
        log.warning("resolve_deployment(%s) failed: %s", name, exc)
    return name


def fetch_logs(deployment, tail_lines=100, previous=False):
    """Select Pods using the Deployment selector; previous=True reads the terminated container."""
    try:
        dep = apps_v1.read_namespaced_deployment(deployment, NAMESPACE)
        sel = ",".join(f"{k}={v}"
                       for k, v in (dep.spec.selector.match_labels or {}).items())
        pods = core_v1.list_namespaced_pod(NAMESPACE, label_selector=sel).items
        if not pods:
            return f"no pods found for deployment {deployment}"
        return core_v1.read_namespaced_pod_log(
            pods[0].metadata.name, NAMESPACE,
            tail_lines=tail_lines, previous=previous)
    except Exception as exc:
        return f"log read failed for {deployment}: {exc}"


def fetch_events(deployment):
    """Events expose failures such as OOM kills that may never reach application logs."""
    try:
        dep = apps_v1.read_namespaced_deployment(deployment, NAMESPACE)
        sel = ",".join(f"{k}={v}"
                       for k, v in (dep.spec.selector.match_labels or {}).items())
        pods = core_v1.list_namespaced_pod(NAMESPACE, label_selector=sel).items
        names = {p.metadata.name for p in pods} | {deployment}

        evts = core_v1.list_namespaced_event(NAMESPACE).items
        rows = []
        for e in evts:
            obj = e.involved_object
            if obj.name in names or (obj.name or "").startswith(deployment + "-"):
                rows.append((e.last_timestamp or e.event_time, e.type,
                             e.reason, (e.message or "")[:160]))
        rows.sort(key=lambda r: (r[0] is not None, r[0]), reverse=True)
        if not rows:
            return "(無相關 Kubernetes Events)"
        return "\n".join(
            f"[{at}] {event_type}/{reason}: {msg}"
            for at, event_type, reason, msg in rows[:15]
        )
    except Exception as exc:
        return f"event read failed: {exc}"


def _alert_namespace(labels):
    return labels.get("namespace") or NAMESPACE


def _job_name(labels, fallback):
    return labels.get("job_name") or labels.get("job") or fallback


def fetch_job_logs(job, namespace, tail_lines=100):
    try:
        # Read the Job first so a missing/wrong namespace produces a direct signal.
        batch_v1.read_namespaced_job(job, namespace)
        pods = core_v1.list_namespaced_pod(
            namespace, label_selector=f"job-name={job}").items
        if not pods:
            return f"no pods found for job {job} in namespace {namespace}"
        chunks = []
        for pod in pods[:3]:
            pod_name = pod.metadata.name
            try:
                pod_log = core_v1.read_namespaced_pod_log(
                    pod_name, namespace, tail_lines=tail_lines)
                chunks.append(f"== pod/{pod_name} ==\n{pod_log}")
            except Exception as exc:
                chunks.append(f"pod log read failed for {pod_name}: {exc}")
        return "\n\n".join(chunks)
    except Exception as exc:
        return f"job log read failed for {job} in namespace {namespace}: {exc}"


def fetch_job_events(job, namespace):
    try:
        pods = core_v1.list_namespaced_pod(
            namespace, label_selector=f"job-name={job}").items
        names = {p.metadata.name for p in pods} | {job}
        evts = core_v1.list_namespaced_event(namespace).items
        rows = []
        for e in evts:
            obj = e.involved_object
            if obj.name in names or (obj.name or "").startswith(job + "-"):
                rows.append((e.last_timestamp or e.event_time, e.type,
                             e.reason, (e.message or "")[:160]))
        rows.sort(key=lambda r: (r[0] is not None, r[0]), reverse=True)
        if not rows:
            return f"(無 job/{job} 相關 Kubernetes Events)"
        return "\n".join(
            f"[{at}] {event_type}/{reason}: {msg}"
            for at, event_type, reason, msg in rows[:15]
        )
    except Exception as exc:
        return f"job event read failed for {job} in namespace {namespace}: {exc}"


def fetch_logs_for_alert(alertname, service, labels, tail_lines=100, previous=False):
    if alertname == "KubeJobFailed":
        return fetch_job_logs(_job_name(labels, service), _alert_namespace(labels),
                              tail_lines=tail_lines)
    return fetch_logs(service, tail_lines=tail_lines, previous=previous)


def fetch_events_for_alert(alertname, service, labels):
    if alertname == "KubeJobFailed":
        return fetch_job_events(_job_name(labels, service), _alert_namespace(labels))
    return fetch_events(service)


def remediate(act):
    if act.action == "notify_only":
        return False
    if act.action == "restart":
        apps_v1.patch_namespaced_deployment(
            act.service, NAMESPACE,
            {"spec": {"template": {"metadata": {"annotations": {
                "kubectl.kubernetes.io/restartedAt":
                    time.strftime("%Y-%m-%dT%H:%M:%SZ")}}}}})
        return True
    if act.action == "rollback":
        # Rollback requires GitOps approval and must never execute through this function.
        log.warning("rollback reached remediate() unexpectedly; refusing")
        return False
    return False


def verify(deployment, wait=None, incident_id=None):
    """Require the new rollout to converge; healthy Pods from the old ReplicaSet are insufficient."""
    waited = VERIFY_WAIT if wait is None else wait
    time.sleep(waited)
    detail = {"waited_seconds": waited}
    try:
        dep = apps_v1.read_namespaced_deployment(deployment, NAMESPACE)
        desired = dep.spec.replicas or 1
        status = dep.status
        conditions = {c.type: c for c in (status.conditions or [])}
        progressing = conditions.get("Progressing")
        available_cond = conditions.get("Available")
        observed = status.observed_generation or 0
        generation = dep.metadata.generation or 0
        updated = status.updated_replicas or 0
        ready = status.ready_replicas or 0
        available = status.available_replicas or 0
        unavailable = status.unavailable_replicas or 0

        detail.update({
            "desired_replicas": desired,
            "generation": generation,
            "observed_generation": observed,
            "updated_replicas": updated,
            "ready_replicas": ready,
            "available_replicas": available,
            "unavailable_replicas": unavailable,
            "progressing_status": getattr(progressing, "status", None),
            "progressing_reason": getattr(progressing, "reason", None),
            "available_status": getattr(available_cond, "status", None),
        })
        ok = (
            observed >= generation and
            updated >= desired and
            ready >= desired and
            available >= desired and
            unavailable == 0 and
            getattr(progressing, "status", None) != "False"
        )
    except Exception as exc:
        log.warning("verify failed: %s", exc)
        detail["error"] = str(exc)
        ok = False
    detail["passed"] = ok
    step(incident_id, "verified", detail)
    return ok
