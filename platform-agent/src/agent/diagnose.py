"""Diagnose support for incident diagnosis."""
from . import genai_semconv as sc
from .config import CIRCUIT_WINDOW_MIN, COOLDOWN_MIN, REQUIRE_HUMAN_APPROVAL
from .db import circuit_open, classify_outcome, close_incident, in_cooldown, log_remediation, lookup_service, open_incident, step
from .k8s import fetch_events_for_alert, fetch_logs_for_alert, remediate, resolve_deployment, verify
from .llm import RemediationAction, decide, embed, hybrid_search, keyword_query
from .notify import notify_owner
from .prom import build_log_query_url, query_dependency_health, query_hpa_status, query_node_health, still_firing
from .sanitize import looks_like_injection, sanitize
from .telemetry import log, tracer


def build_prompt(service, alertname, logs, similar, meta,
                 events="", node="", deps="", hpa=""):
    """Use a fixed evidence set to bound model access and keep HPA in charge of replicas."""
    hist = "\n".join(f"- {s}: {sm} -> {r}"
                     for s, sm, r, _ in similar) or "(無相似歷史事故)"
    deploy_hint = ""
    if meta.get("last_deploy_at"):
        deploy_hint = (f"\n最近一次部署:{meta['last_deploy_at']:%Y-%m-%d %H:%M UTC}。"
                       f"若告警發生在部署後不久,rollback 的可能性提高。")
    runbook = (f"\n該服務既有 runbook:{meta['runbook_url']}"
               if meta.get("runbook_url") else "")
    evidence = ""
    if node or deps or events or hpa:
        evidence = f"""
節點狀態:
{node or '(未查詢)'}

相依服務狀態:
{deps or '(未查詢)'}

HPA 狀態:
{hpa or '(未查詢)'}

Kubernetes Events(最近 15 筆,通常寫明了「為什麼」):
{events or '(未查詢)'}
"""
    return f"""你是 SRE 判讀助手。根據以下資訊決定修復動作。

告警:{alertname}
服務(Deployment 名):{service}{deploy_hint}{runbook}
{evidence}
最近日誌(已脫敏):
{logs[:2500]}

相似歷史事故與當時解法(僅列出已驗證有效的):
{hist}

重要判斷原則:
- replicas 由 Kubernetes HPA 管理。不要建議 scale,不要輸出 replicas。
- HPAMaxedOut、HPAScalingInactive 或 Pending/Unschedulable 屬容量或排程問題,
  應保留證據並 notify_only,交由平台/節點容量流程處理。
- 若相依服務(如 postgres)本身不健康(locks 高、長交易存在),
  重啟或擴容本服務通常無效,甚至會因為重建連線而加重上游負擔 ——
  這種情況應選 notify_only。
- 若節點 steal time 偏高,問題可能在基礎設施層而非應用層,
  加機器無效 —— 應選 notify_only。

只輸出一個 JSON 物件,不要任何其他文字:
{{"action": "restart|rollback|notify_only", "service": "{service}",
  "reason": "簡短理由"}}
不確定或風險高時,一律用 notify_only。"""


def apply_guards(act, service, meta, alertname, alert_service):
    """Apply policy to model output before any Kubernetes write is attempted."""
    guard = {"target_match": True, "l2_policy": None, "tier_policy": None,
             "human_approval_required": REQUIRE_HUMAN_APPROVAL,
             "circuit_open": False, "still_firing": None,
             "downgraded_to": None, "downgraded_by": None}

    if act.action != "notify_only" and act.service != service:
        guard["target_match"] = False
        guard["downgraded_to"], guard["downgraded_by"] = \
            "notify_only", "target_mismatch"
        log.warning("model targeted %s but alert was %s; downgrading",
                    act.service, service)
        act = RemediationAction(action="notify_only", service=service,
                                reason="model targeted a different service")
    elif act.action == "rollback":
        guard["l2_policy"] = "核心 W3 尚未實作 rollback；需走延伸 GitOps 核准"
        guard["downgraded_to"], guard["downgraded_by"] = \
            "notify_only", "l2_not_implemented"
        act = RemediationAction(
            action="notify_only", service=service,
            reason="rollback 屬 L2；核心 W3 尚未實作，降級為通知")
    elif not meta["auto_remediate"] or meta["tier"] == 0:
        guard["tier_policy"] = f"tier-{meta['tier']},政策上不自動修復"
        guard["downgraded_to"], guard["downgraded_by"] = \
            "notify_only", "tier_policy"
        act = RemediationAction(
            action="notify_only", service=service,
            reason=f"服務分級 tier-{meta['tier']},政策上不自動修復")
    elif REQUIRE_HUMAN_APPROVAL:
        guard["downgraded_to"], guard["downgraded_by"] = \
            "notify_only", "human_approval_required"
        act = RemediationAction(
            action="notify_only", service=service,
            reason="需要人工核准後才可執行正式環境修復")
    elif circuit_open():
        guard["circuit_open"] = True
        guard["downgraded_to"], guard["downgraded_by"] = \
            "notify_only", "circuit_breaker"
        act = RemediationAction(
            action="notify_only", service=service,
            reason=f"斷路器開啟:{CIRCUIT_WINDOW_MIN} 分鐘內已達修復上限")
    elif act.action != "notify_only":
        # None means the alert check was not run, not that it passed.
        if not still_firing(alertname, alert_service):
            guard["still_firing"] = False
            guard["downgraded_to"], guard["downgraded_by"] = \
                "notify_only", "alert_resolved"
            act = RemediationAction(action="notify_only", service=service,
                                    reason="告警已自行恢復,不需修復")
        else:
            guard["tier_policy"] = f"tier {meta['tier']} + 自動修復已啟用"
            guard["still_firing"] = True
    # Keep the audited target aligned with the resolved Deployment, including notification-only results.
    if act.action == "notify_only" and act.service != service:
        act = RemediationAction(action="notify_only", service=service,
                                reason=act.reason)

    return act, guard


def retrieve_history(iid, alertname, service, clean):
    """Record the retrieval evidence used by the diagnosis."""
    vec = embed(f"{alertname} {service}: {clean[:2000]}")
    kw = keyword_query(clean, alertname)
    log.info("hybrid keywords: %s", kw)
    similar = hybrid_search(kw, vec)
    # Query columns are service, summary, resolution, score.
    step(iid, "retrieved", {
        "keyword_query": kw,
        "hit_count": len(similar),
        "hits": [{"service": r[0], "summary": (r[1] or "")[:120],
                  "resolution": (r[2] or "")[:120],
                  "score": round(float(r[3]), 4)} for r in similar]})

    return vec, similar


def diagnose(alert):
    """Record evidence, apply policy, and verify any action before recording recovery."""
    labels = alert.get("labels", {})
    alertname = labels.get("alertname", "unknown")
    # Keep Alertmanager's original service label so still_firing() can query it precisely.
    # PodNotReady's service label is a Pod name; only after resolve_deployment() does it become a Deployment name.
    alert_service = labels.get("service") or labels.get("pod") or "unknown"
    raw_name = alert_service
    service = resolve_deployment(raw_name)
    meta = lookup_service(service)
    started_at = labels.get("startsAt") or alert.get("startsAt")

    if in_cooldown(alertname, service):
        # Record cooldown decisions so skipped alerts remain visible in the timeline.
        iid = open_incident(alertname, service, None, started_at)
        step(iid, "queued", {
            "cooldown": True, "cooldown_min": COOLDOWN_MIN,
            "note": "同告警同服務在冷卻窗內,未進入判讀"})
        close_incident(iid, status="skipped_cooldown", outcome="notify_only",
                       summary=f"[{alertname}] 冷卻窗內,未判讀",
                       resolution="skipped: cooldown")
        log.info("skip %s/%s: cooldown", alertname, service)
        return

    with tracer.start_as_current_span(f"{sc.OP_INVOKE_AGENT} diagnose") as root:
        root.set_attribute(sc.ATTR_OPERATION, sc.OP_INVOKE_AGENT)
        root.set_attribute(sc.ATTR_ALERTNAME, alertname)
        root.set_attribute(sc.ATTR_SERVICE, service)
        trace_id = format(root.get_span_context().trace_id, "032x")

        iid = open_incident(alertname, service, trace_id, started_at)
        step(iid, "queued", {"cooldown": False, "group_dedup": True,
                             "tier": meta["tier"],
                             "auto_remediate": meta["auto_remediate"]})
        clean = ""
        clean_events = ""
        try:
            # The previous container has the crash evidence; fall back when its log is unavailable.
            if alertname == "PodCrashLooping":
                raw_logs = fetch_logs_for_alert(
                    alertname, service, labels, previous=True)
                if raw_logs.startswith("log read failed"):
                    raw_logs = fetch_logs_for_alert(alertname, service, labels)
            else:
                raw_logs = fetch_logs_for_alert(alertname, service, labels)
            raw_events = fetch_events_for_alert(alertname, service, labels)

            # Event messages can contain attacker-controlled content; sanitize and check them like logs.
            protected_names = {
                service, raw_name, alert_service,
                labels.get("job_name"), labels.get("job"), labels.get("namespace"),
            }
            clean, log_spans, log_ents, log_protected = sanitize(
                raw_logs, protected_names=protected_names)
            clean_events, evt_spans, evt_ents, evt_protected = sanitize(
                raw_events, protected_names=protected_names)
            step(iid, "sanitized", {
                "entities_masked": log_ents + evt_ents,
                "protected_resource_matches": log_protected + evt_protected,
                "masked_spans": log_spans,
                "excerpt": clean[:500],
                "log_query_url": build_log_query_url(
                    meta.get("log_query_url_template"), service)})
            step(iid, "events_collected", {"excerpt": clean_events[:800],
                                           "entities_masked": evt_ents})

            if looks_like_injection(clean) or looks_like_injection(clean_events):
                raise ValueError("suspected prompt injection, refused")
            node_ev = query_node_health()
            deps_ev = query_dependency_health(meta.get("depends_on"))
            hpa_ev = query_hpa_status(service)
            step(iid, "evidence_gathered", {
                "node": node_ev, "deps": deps_ev, "hpa": hpa_ev})

            # 2. Hybrid Search retrieves historical incidents
            vec, similar = retrieve_history(iid, alertname, service, clean)

            # 3. Diagnose via LiteLLM, constrained by structured output
            prompt = build_prompt(service, alertname, clean, similar, meta,
                                  events=clean_events, node=node_ev,
                                  deps=deps_ev, hpa=hpa_ev)
            act, llm = decide(prompt)
            model_action = act.action
            model_reason = act.reason
            step(iid, "judged", {
                "model": llm["model"], "input_tokens": llm["input_tokens"],
                "output_tokens": llm["output_tokens"],
                "cost_usd": llm["cost_usd"], "action": act.action,
                "reason": act.reason})

            # Downgrade unsupported actions before recording them as attempted remediation.
            act, guard = apply_guards(act, service, meta, alertname, alert_service)

            step(iid, "guarded", guard)

            # 5. Tiered remediation + verification
            acted = remediate(act)
            if acted:
                step(iid, "remediated", {"action": act.action,
                                         "target": f"deploy/{service}"})
            ok = verify(service, incident_id=iid) if acted else None
            outcome = classify_outcome(acted, ok)

            root.set_attribute(sc.ATTR_ACTION, act.action)
            root.set_attribute(sc.ATTR_VERIFIED, bool(ok))

            # 6. Audit trail and knowledge-base write-back (all into Postgres)
            log_remediation(alertname, act, ok, trace_id, incident_id=iid)
            close_incident(iid, status="closed", outcome=outcome,
                           summary=f"[{alertname}] {clean[:500]}",
                           resolution=f"{act.action}: {act.reason}", vec=vec)
            step(iid, "written_back", {"outcome": outcome,
                                       "in_rag": outcome in ("verified", "human")})

            if not acted or ok is False:
                notify_owner(
                    meta, service, alertname, trace_id,
                    kind="awaiting_decision" if not acted else "verify_failed",
                    action=act.action, reason=act.reason, verified=ok,
                    downgraded_by=guard.get("downgraded_by"),
                    escalate=(meta["tier"] <= 1), incident_id=iid,
                    log_excerpt=clean, events_excerpt=clean_events,
                    alert_labels=labels, model_action=model_action,
                    model_reason=model_reason)
            log.info("done %s/%s action=%s verified=%s outcome=%s",
                     alertname, service, act.action, ok, outcome)
        except Exception as exc:
            # Keep failed diagnosis running so the UI stall check also covers workers killed before recording failure.
            step(iid, "failed", {"error": str(exc)[:300]})
            log.exception("diagnose failed for %s", service)
            notify_owner(meta, service, alertname, trace_id,
                         kind="diagnose_error", error=str(exc)[:300],
                         incident_id=iid, log_excerpt=clean,
                         events_excerpt=clean_events, alert_labels=labels)


def diagnose_group(payload):
    """Keep one trace for the Alertmanager group while diagnosing alerts individually."""
    alerts = payload.get("alerts", [])
    with tracer.start_as_current_span("alert_group") as span:
        span.set_attribute("w3.group.key", payload.get("groupKey", ""))
        span.set_attribute("w3.group.size", len(alerts))
        for alert in alerts:
            diagnose(alert)
