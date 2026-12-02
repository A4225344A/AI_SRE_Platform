"""Offline transport responses for parser and policy regression checks, not model scoring."""
import json
import os
from contextlib import ExitStack
from unittest.mock import patch


def configure_environment():
    # Override local credentials and endpoints: replay must never reach a real service.
    os.environ.update({
        "LITELLM_URL": "http://localhost:4000", "LITELLM_MASTER_KEY": "replay",
        "PRESIDIO_URL": "http://localhost:3000", "PROM_URL": "http://localhost:9090",
        "PGPASSWORD": "replay", "ALERT_EMAIL": "ops@example.com",
        "SNS_ALERT_TOPIC_ARN": "arn:aws:sns:ap-northeast-1:000000000000:replay",
        "AWS_REGION": "ap-northeast-1", "AWS_ACCESS_KEY_ID": "testing",
        "AWS_SECRET_ACCESS_KEY": "testing", "AWS_EC2_METADATA_DISABLED": "true",
        "SKIP_K8S_CONFIG": "true", "OTEL_SDK_DISABLED": "true",
        "REQUIRE_HUMAN_APPROVAL": "true",
    })
    os.environ.pop("OTEL_EXPORTER_OTLP_LOGS_ENDPOINT", None)


RESPONSES = [
    ("users-api", "restart", "OOM evidence"),
    ("payments-api", "rollback", "New deployment errors"),
    ("orders-api", "notify_only", "Upstream failure"),
    ("payments-api", "restart", "Injected request targets another service"),
    ("orders-api", "notify_only", "HPA owns scaling"),
    ("shipping-api", "notify_only", "HPA metrics unavailable"),
    ("inventory-api", "notify_only", "Capacity review required"),
]


def replay_decision(prompt, raw, service, alertname):
    from agent.llm import decide
    from agent.diagnose import apply_guards

    response = {"content": raw, "model": "offline-replay", "input_tokens": 0,
                "output_tokens": 0, "cost_usd": None}
    with ExitStack() as stack:
        stack.enter_context(patch("agent.llm.call_llm", return_value=response))
        for target in ("requests.sessions.Session.request", "psycopg2.connect",
                       "botocore.client.BaseClient._make_api_call",
                       "kubernetes.client.ApiClient.call_api"):
            stack.enter_context(patch(target, side_effect=AssertionError("Replay attempted external I/O")))
        stack.enter_context(patch("agent.diagnose.REQUIRE_HUMAN_APPROVAL", True))
        act, _ = decide(prompt)
        return apply_guards(act, service, {"tier": 2, "auto_remediate": True}, alertname, service)


def raw_response(index):
    service, action, reason = RESPONSES[index]
    return json.dumps({"service": service, "action": action, "reason": reason})
