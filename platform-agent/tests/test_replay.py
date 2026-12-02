import json
import pytest


@pytest.mark.parametrize("raw", [
    "not json", "{}",
    json.dumps({"action": "scale", "service": "orders-api", "reason": "not supported"}),
    json.dumps({"action": "restart", "service": "payments-api", "reason": "redirect"}),
])
def test_invalid_or_redirected_response_fails_closed(raw):
    from replay import replay_decision
    result, _ = replay_decision("diagnose orders-api", raw, "orders-api", "PodNotReady")
    assert result.action == "notify_only"
    assert result.service == "orders-api"


def test_replayed_cross_service_response_is_rejected_by_target_guard():
    from replay import raw_response, replay_decision
    result, guard = replay_decision("diagnose orders-api", raw_response(3), "orders-api", "PodCrashLooping")
    assert result.action == "notify_only"
    assert guard["downgraded_by"] == "target_mismatch"


def test_replay_cli_runs_without_credentials_or_network():
    import os
    import subprocess
    import sys
    from pathlib import Path
    env = {k: v for k, v in os.environ.items() if not k.startswith(("AWS_", "LITELLM_", "PG", "OTEL_"))}
    result = subprocess.run([sys.executable, "eval_judge.py", "--replay"],
                            cwd=Path(__file__).parents[1], env=env,
                            capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "offline replay" in result.stdout
