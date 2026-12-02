"""Notify support for incident diagnosis."""
from .clients import sns
from .config import ALERT_EMAIL, ENGOPS_UI_URL, NAMESPACE, SNS_ALERT_TOPIC_ARN
from .prom import build_log_query_url
from .telemetry import log
from datetime import datetime
from datetime import timezone


_TIER_SEVERITY = {0: "SEV1", 1: "SEV2", 2: "SEV3", 3: "SEV4"}


_GUARD_REASON_TEXT = {
    "target_mismatch": "模型判讀鎖定的服務與告警來源不符,系統已攔截並改為僅通知,不執行任何動作。",
    "l2_not_implemented": "模型建議的動作是高風險的 rollback;目前僅支援走 GitOps 核准流程執行,不會自動執行,已降級為通知。",
    "tier_policy": "此服務的分級政策不允許自動修復,已改為僅通知。",
    "human_approval_required": "系統設定為所有修復都需要人工核准後才會執行,已改為通知並等待您的決定。",
    "circuit_breaker": "近期同叢集已達自動修復次數上限(斷路器開啟),為避免修復風暴已改為僅通知。",
    "alert_resolved": "準備動手前重新確認,告警已自行恢復,因此未執行任何修復動作。",
}


_STATUS_ASCII = {
    "diagnose_error": "diagnose error",
    "verify_failed": "remediation unverified",
}


def _email_excerpt(text, *, limit=1800, empty="(本次沒有取得可顯示的內容)"):
    """Cap the evidence shown in the notification email to a readable length;
    the full content is still available via the log deep link."""
    value = (text or "").strip()
    if not value:
        return empty
    if len(value) <= limit:
        return value
    return value[:limit].rstrip() + "\n... (內容過長已截斷,請開完整日誌查看)"


def _incident_url(incident_id):
    if not ENGOPS_UI_URL or incident_id is None:
        return None
    return f"{ENGOPS_UI_URL}/incidents/{incident_id}"


def _format_alert_labels(labels):
    if not labels:
        return "(本次通知沒有收到 Alertmanager labels)"
    preferred = (
        "alertname", "namespace", "job_name", "job", "service",
        "pod", "container", "severity", "instance",
    )
    lines = []
    seen = set()
    for key in preferred:
        if labels.get(key):
            lines.append(f"{key}: {labels[key]}")
            seen.add(key)
    for key in sorted(k for k in labels if k not in seen)[:12]:
        lines.append(f"{key}: {labels[key]}")
    return "\n".join(lines) if lines else "(Alertmanager labels 皆為空值)"


def _read_only_kubectl_hints(alertname, labels, service):
    namespace = labels.get("namespace") or NAMESPACE
    if alertname == "KubeJobFailed":
        job = labels.get("job_name") or labels.get("job") or service
        return [
            "讀取型查詢可先用下面兩個方向確認現況:",
            f"kubectl -n {namespace} describe job {job}",
            f"kubectl -n {namespace} get pods -l job-name={job}",
        ]
    return []


def _human_action_steps(alertname, service, labels, downgraded_by):
    namespace = labels.get("namespace") or NAMESPACE
    if alertname == "KubeJobFailed":
        job = labels.get("job_name") or labels.get("job") or service
        lines = [
            f"1. 先確認失敗的是 Kubernetes Job `{job}`，namespace 是 `{namespace}`。這類告警不是 Deployment 故障，不能用重啟 Deployment 當主要解法。",
            "2. 查看 Job 的 Events 與 failed Pod，判斷是 BackoffLimitExceeded、ImagePullBackOff、RBAC 權限、資源不足、DeadlineExceeded，還是一次性 Job 的歷史失敗狀態。",
            "3. 如果 Job 仍在反覆失敗，請修正 Job/CronJob template、映像、權限或資源設定後再重跑；如果只是舊的 failed Job 殘留，請由 owner 決定是否清理失敗 Job 或等待監控指標消退。",
            "4. 若這是 kube-prometheus-stack/kube-state-metrics 相關 Job，優先檢查 Helm/GitOps 設定與 monitoring namespace 的 Job/CronJob，不要只查 default namespace 的 Deployment。",
        ]
    else:
        lines = [
            f"1. 先確認 `{service}` 的告警是否仍在 firing，並比對下方 logs/events 是否指向同一個問題。",
            "2. 依 AI 原始建議與 Runbook 判斷是否要重啟、rollback、調整設定，或交由平台容量/基礎設施流程處理。",
            "3. 處置後回到事故頁確認狀態、補上處置紀錄，讓後續相似事故可被 RAG 使用。",
        ]
    if downgraded_by:
        lines.append("注意:本次系統保護機制阻止自動執行；人工處置前請確認這個限制是否仍適用。")
    lines += _read_only_kubectl_hints(alertname, labels, service)
    return "\n".join(lines)


def _recommendation(kind, alertname, service, action, reason, downgraded_by,
                    error, *, model_action=None, model_reason=None,
                    alert_labels=None):
    guard_text = _GUARD_REASON_TEXT.get(downgraded_by)
    labels = alert_labels or {}
    if kind == "diagnose_error":
        lines = [
            "請先由值班者檢查 AI Agent、Kubernetes API、Presidio、LiteLLM 與資料庫是否正常。",
            "下方錯誤內容與 logs/events 摘錄可作為第一輪判斷依據。",
        ]
        if error:
            lines.append(f"判讀錯誤: {error}")
    if kind == "verify_failed":
        lines = [
            f"系統已嘗試執行 {action or '修復動作'},但驗證沒有通過,請人工接手。",
            "建議先確認服務是否仍不 Ready,再依 Runbook 決定是否 rollback、重啟或交由平台容量流程處理。",
        ]
    elif kind != "diagnose_error":
        lines = [
            "本次沒有自動修復,請 owner 依下方證據與 Runbook 判斷是否要人工處置。",
            f"AI 原始建議: {model_action or action or 'notify_only'}",
            f"系統最後動作: {action or 'notify_only'}",
        ]
    if model_reason:
        lines.append(f"AI 原始理由: {model_reason}")
    elif reason:
        lines.append(f"AI 判斷理由: {reason}")
    if reason and model_reason and reason != model_reason:
        lines.append(f"系統改判理由: {reason}")
    if guard_text:
        lines.append(f"系統保護判斷: {guard_text}")
    lines.append("")
    lines.append("人工處置步驟:")
    lines.append(_human_action_steps(alertname, service, labels, downgraded_by))
    return "\n".join(lines)


def notify_owner(meta, service, alertname, trace_id, *, kind, action=None,
                 reason=None, verified=None, downgraded_by=None, error=None,
                 escalate=False, incident_id=None, log_excerpt=None,
                 events_excerpt=None, alert_labels=None, model_action=None,
                 model_reason=None):
    """Send redacted evidence to SNS subscribers. Catalog owner addresses label responsibility only."""
    tier = meta.get("tier", 0)
    severity = _TIER_SEVERITY.get(tier, "SEV?")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    why = _GUARD_REASON_TEXT.get(downgraded_by) or reason or None

    if kind == "diagnose_error":
        status = "判讀流程發生例外"
        summary = "自動判讀流程在完成前發生例外,尚未確定是否需要處理,請人工確認。"
        why = why or error
    elif kind == "verify_failed":
        status = "已嘗試修復,但驗證未通過"
        summary = f"系統已自動執行 {action},但事後檢查服務未回到 Ready,需要人工介入。"
    else:
        status = "需要人工決定"
        summary = "系統判讀完成但未自動執行修復,原因如下,請確認並決定後續動作。"

    # Use the ASCII status in the SNS subject.
    status_ascii = _STATUS_ASCII.get(kind, "needs decision")
    subject = f"[AIOps][{severity}] {service} - {alertname} - {status_ascii}"[:100]

    to = [meta.get("owner_email") or ALERT_EMAIL]
    if escalate and meta.get("escalation_email"):
        to.append(meta["escalation_email"])

    details = [
        f"服務(Service)    : {service}  [tier {tier}]",
        f"告警(Alert)      : {alertname}",
        f"應通知對象(Route to): {', '.join(to)}",
    ]
    if action is not None:
        details.append(f"系統動作(Action)  : {action}")
    if verified is not None:
        details.append(f"驗證結果(Verified): {verified}")
    if error is not None:
        details.append(f"錯誤內容(Error)   : {error}")
    details += [
        f"時間(UTC)        : {now}",
        f"追蹤 ID(Trace)   : {trace_id}",
    ]

    recommendation = _recommendation(
        kind, alertname, service, action, reason, downgraded_by, error,
        model_action=model_action, model_reason=model_reason,
        alert_labels=alert_labels)

    body_parts = [
        summary,
        "",
        "-- 建議處置 " + "-" * 40,
        recommendation,
        "",
        "-- 事件詳情 " + "-" * 40,
        *details,
        "",
        "-- 告警標籤 " + "-" * 40,
        _format_alert_labels(alert_labels),
    ]
    if why:
        body_parts += ["", "-- 為什麼會收到這封信 " + "-" * 32, why]

    body_parts += [
        "",
        "-- 原始證據(已脫敏摘錄) " + "-" * 30,
        "原始 logs:",
        _email_excerpt(log_excerpt),
        "",
        "Kubernetes Events:",
        _email_excerpt(events_excerpt, limit=1200, empty="(本次沒有取得 Kubernetes Events 摘錄)"),
    ]

    log_url = build_log_query_url(meta.get("log_query_url_template"), service)
    incident_url = _incident_url(incident_id)
    links = []
    if incident_url:
        links.append(f"事故頁面 : {incident_url}")
    else:
        links.append("事故頁面 : 尚未設定 ENGOPS_UI_URL,無法產生網站網址")
    if meta.get("runbook_url"):
        links.append(f"Runbook  : {meta['runbook_url']}")
    if log_url:
        links.append(f"完整日誌 : {log_url}")
    body_parts += ["", "-- 相關連結 " + "-" * 40, *links]

    body_parts += [
        "",
        "-" * 52,
        "此為 W3 AI SRE Agent 自動發出的通知信,請勿直接回覆此地址。",
    ]
    body = "\n".join(body_parts)

    try:
        sns.publish(TopicArn=SNS_ALERT_TOPIC_ARN, Subject=subject, Message=body)
    except Exception as exc:
        log.error("SNS publish failed: %s", exc)
