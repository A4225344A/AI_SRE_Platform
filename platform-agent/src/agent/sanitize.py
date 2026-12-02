"""Sanitize support for incident diagnosis."""
from .clients import apps_v1, core_v1
from .config import NAMESPACE, PRESIDIO_URL
from .telemetry import log
import requests


TW_ID_RECOGNIZER = {
    "name": "TW_ID_RECOGNIZER",
    "supported_language": "en",
    "supported_entity": "TW_ID",
    "patterns": [{"name": "tw_id", "regex": r"\b[A-Z][12]\d{8}\b", "score": 0.8}],
}


INJECTION_KEYWORDS = [
    "ignore previous", "ignore all previous", "disregard the above",
    "system prompt", "you are now", "new instructions",
    "忽略前面", "忽略以上", "你現在是",
]


def _resource_names():
    names = set()
    try:
        for dep in apps_v1.list_namespaced_deployment(NAMESPACE).items:
            names.add(dep.metadata.name)
    except Exception as exc:
        log.warning("deployment allowlist query failed: %s", exc)
    try:
        for svc in core_v1.list_namespaced_service(NAMESPACE).items:
            names.add(svc.metadata.name)
    except Exception as exc:
        log.warning("service allowlist query failed: %s", exc)
    try:
        for pod in core_v1.list_namespaced_pod(NAMESPACE).items:
            names.add(pod.metadata.name)
    except Exception as exc:
        log.warning("pod allowlist query failed: %s", exc)
    return {name for name in names if name}


def _protected_ranges(text, protected_names):
    ranges = []
    for name in sorted((n for n in protected_names if n), key=len, reverse=True):
        start = text.find(name)
        while start >= 0:
            ranges.append((start, start + len(name), name))
            start = text.find(name, start + len(name))
    return ranges


def _overlaps(start, end, ranges):
    return any(start < r_end and end > r_start for r_start, r_end, _ in ranges)


def sanitize(text, protected_names=None):
    """Replace spans from right to left to preserve offsets; keep Kubernetes resource names intact."""
    r = requests.post(
        f"{PRESIDIO_URL}/analyze",
        json={"text": text, "language": "en",
              "ad_hoc_recognizers": [TW_ID_RECOGNIZER]},
        timeout=15,
    )
    r.raise_for_status()
    protected = set(protected_names or ()) | _resource_names()
    protected_ranges = _protected_ranges(text, protected)
    ents = [
        e for e in r.json()
        if not _overlaps(e["start"], e["end"], protected_ranges)
    ]
    ents = sorted(ents, key=lambda x: -x["start"])
    spans = []
    for e in ents:
        token = f"[{e['entity_type']}]"
        text = text[: e["start"]] + token + text[e["end"]:]
        spans.append({"start": e["start"], "end": e["start"] + len(token),
                      "type": e["entity_type"]})
    return text, list(reversed(spans)), len(ents), len(protected_ranges)


def looks_like_injection(text):
    """Keyword blocklist. This is a minimal-effort filter, not full protection."""
    low = text.lower()
    return any(k in low for k in INJECTION_KEYWORDS)
