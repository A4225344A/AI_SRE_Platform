"""Llm support for incident diagnosis."""
from . import genai_semconv as sc
from .config import LITELLM_KEY, LITELLM_URL, USE_STRUCTURED
from .db import db
from .telemetry import log, tracer
from contextlib import closing
from pydantic import BaseModel
from pydantic import Field
from pydantic import ValidationError
from typing import Literal
import json
import re
import requests


class RemediationAction(BaseModel):
    action: Literal["restart", "rollback", "notify_only"]
    service: str = Field(min_length=1, max_length=63)
    reason: str = Field(min_length=1, max_length=500)


def _strip_bedrock_unsupported_schema_keywords(value):
    if isinstance(value, dict):
        for key in ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"):
            value.pop(key, None)
        for child in value.values():
            _strip_bedrock_unsupported_schema_keywords(child)
    elif isinstance(value, list):
        for child in value:
            _strip_bedrock_unsupported_schema_keywords(child)


def response_format():
    """Use the same schema for model decoding constraints and local validation."""
    schema = RemediationAction.model_json_schema()
    schema["additionalProperties"] = False
    _strip_bedrock_unsupported_schema_keywords(schema)
    return {"type": "json_schema",
            "json_schema": {"name": "remediation_action",
                            "strict": True, "schema": schema}}


def embed(text):
    r = requests.post(
        f"{LITELLM_URL}/v1/embeddings",
        headers={"Authorization": f"Bearer {LITELLM_KEY}"},
        json={"model": "embed", "input": text},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["data"][0]["embedding"]


_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9]{3,23}")


_STOPWORDS = {
    "info", "warn", "warning", "error", "debug", "trace", "level", "time",
    "true", "false", "null", "none", "http", "https", "request", "response",
    "message", "logger", "thread", "class", "java", "python", "main", "with",
    "from", "this", "that", "have", "been", "will", "when", "then", "your",
}


def keyword_query(text, alertname, limit=10):
    """Join selected log terms with OR; requiring every word would discard useful matches."""
    seen, out = set(), []
    for tok in _TOKEN_RE.findall(text or ""):
        low = tok.lower()
        if low in _STOPWORDS or low in seen:
            continue
        seen.add(low)
        out.append(low)
        if len(out) >= limit:
            break
    alert_low = (alertname or "").lower()
    if alert_low and alert_low not in seen:
        out.append(alert_low)
    return " OR ".join(out) if out else (alertname or "")


HYBRID_SQL = """
WITH vec AS (
  SELECT id, ROW_NUMBER() OVER (ORDER BY embedding <=> CAST(%(v)s AS vector)) AS rnk
  FROM incidents
  WHERE embedding IS NOT NULL AND outcome IN ('verified','human')
  ORDER BY embedding <=> CAST(%(v)s AS vector) LIMIT 20
),
kw AS (
  SELECT id, ROW_NUMBER() OVER (
           ORDER BY ts_rank(summary_tsv,
                            websearch_to_tsquery('english', %(q)s)) DESC) AS rnk
  FROM incidents
  WHERE summary_tsv @@ websearch_to_tsquery('english', %(q)s)
    AND outcome IN ('verified','human')
  LIMIT 20
)
SELECT i.service, i.summary, i.resolution,
       (COALESCE(1.0/(60+vec.rnk),0) + COALESCE(1.0/(60+kw.rnk),0))
       * POWER(0.5, EXTRACT(EPOCH FROM (now() - i.created_at)) / (30 * 86400))
       * i.trust_weight AS score                      
FROM incidents i
LEFT JOIN vec ON vec.id = i.id
LEFT JOIN kw  ON kw.id  = i.id
WHERE vec.id IS NOT NULL OR kw.id IS NOT NULL
ORDER BY score DESC LIMIT 3;
"""


def hybrid_search(keywords, vec):
    """Combine keyword and vector ranks, weighted by the stored trust score."""
    vector_literal = "[" + ",".join(str(x) for x in vec) + "]"
    with closing(db()) as conn, conn, conn.cursor() as cur:
        cur.execute(HYBRID_SQL, {"v": vector_literal, "q": keywords})
        return cur.fetchall()


def call_llm(prompt, schema=None):
    """Return model output and usage for the incident timeline; unknown cost stays None."""
    with tracer.start_as_current_span(f"{sc.OP_CHAT} judge") as span:
        span.set_attribute(sc.ATTR_OPERATION, sc.OP_CHAT)
        span.set_attribute(sc.ATTR_PROVIDER, "aws.bedrock")
        span.set_attribute(sc.ATTR_REQ_MODEL, "judge")

        body = {"model": "judge",
                "messages": [{"role": "user", "content": prompt}]}
        if schema is not None:
            body["response_format"] = schema

        r = requests.post(
            f"{LITELLM_URL}/v1/chat/completions",
            headers={"Authorization": f"Bearer {LITELLM_KEY}"},
            json=body, timeout=60,
        )
        if not r.ok:
            log.error("LiteLLM chat failed: status=%s body=%s",
                      r.status_code, r.text[:1000])
        r.raise_for_status()
        data = r.json()
        usage = data.get("usage", {}) or {}
        hidden = data.get("_hidden_params", {}) or {}   # LiteLLM's cost field
        cost = hidden.get("response_cost")               # Unverified -- see "still unverified" notes

        span.set_attribute(sc.ATTR_IN_TOKENS, usage.get("prompt_tokens", 0))
        span.set_attribute(sc.ATTR_OUT_TOKENS, usage.get("completion_tokens", 0))
        span.set_attribute(sc.ATTR_RESP_MODEL, data.get("model", "unknown"))
        if cost is not None:
            span.set_attribute("w3.gen_ai.cost_usd", cost)   # Custom attribute, "w3." prefix

        return {
            "content": data["choices"][0]["message"]["content"],
            "input_tokens": usage.get("prompt_tokens", 0),
            "output_tokens": usage.get("completion_tokens", 0),
            "model": data.get("model", "unknown"),
            "cost_usd": cost,
        }


JSON_RE = re.compile(r"\{.*\}", re.S)


STRICTER = (
    "\n\n嚴格要求:只輸出一個 JSON 物件,不要任何說明文字或 markdown 圍欄。"
    "欄位為 action(只能是 restart/rollback/notify_only)、service、reason。"
    "不要輸出 scale 或 replicas；replicas 由 Kubernetes HPA 管理。"
)


def extract_json(raw):
    m = JSON_RE.search(raw or "")
    if not m:
        raise json.JSONDecodeError("no json object found", raw or "", 0)
    return m.group(0)


def decide(prompt, retries=2):
    """Validate model output and fall back to notification after parsing retries fail."""
    fmt = response_format() if USE_STRUCTURED else None
    llm = call_llm(prompt, schema=fmt)
    raw = llm["content"]
    for attempt in range(retries + 1):
        try:
            payload = raw if USE_STRUCTURED else extract_json(raw)
            act = RemediationAction(**json.loads(payload))
            return act, llm
        except (json.JSONDecodeError, ValidationError, TypeError) as exc:
            log.warning("parse failed (attempt %d): %s", attempt, exc)
            if attempt >= retries:
                break
            try:
                # Even structured output failed, meaning something is wrong on the
                # gateway/model side; fall back to the unstructured path
                llm = call_llm(prompt + STRICTER, schema=None)
                raw = llm["content"]
            except Exception:
                break
    act = RemediationAction(action="notify_only", service="unknown",
                            reason="schema validation failed after retries")
    return act, llm
