# Incident Response Agent

Receives Alertmanager webhooks, stores work in PostgreSQL, and records diagnostic evidence and policy decisions. Kubernetes access is read-only in the checked-in deployment.

## Layout

| Module | Responsibility |
| --- | --- |
| `src/agent/app.py` | Flask routes and stored-incident Q&A |
| `src/agent/config.py` | Environment settings, loaded before clients are created |
| `src/agent/clients.py`, `telemetry.py` | Kubernetes, SNS, and telemetry initialization |
| `src/agent/db.py`, `queue.py` | Incident records, rate limits, and alert jobs |
| `src/agent/sanitize.py`, `prom.py` | Evidence redaction and monitoring queries |
| `src/agent/k8s.py` | Kubernetes reads, action handling, and rollout verification |
| `src/agent/llm.py`, `notify.py` | Model calls, retrieval, and notifications |
| `src/agent/diagnose.py` | Prompt construction, guards, and diagnosis stages |

`python -m agent` starts the server and queue worker from `src/`. Importing the package alone starts neither. Set environment variables before importing runtime modules; required settings and client initialization remain at process startup.

## Checks

Install the locked runtime dependencies in Linux with Python 3.11, matching the Dockerfile. Install `pytest==9.1.1` for development, then run from this directory:

```bash
python -m pytest
python eval_judge.py --replay
```

Tests use a shared environment fixture and mocked services. CI also prints line coverage with pytest-cov; it does not claim complete integration coverage. Replay supplies fixed raw model responses to the real parser and policy guards, including a response targeting another service. It blocks network/database calls and is not a model-quality benchmark.

For a live model evaluation, run `python eval_judge.py` with the required service configuration. `--report` stores live evaluation results in PostgreSQL; it cannot be combined with `--replay`.

## Dependencies and deployment

Change `requirements.in`, then manually run [Sync requirements.lock](../.github/workflows/agent-sync-requirements-lock.yml). This resolves and hashes dependencies on Linux/Python 3.11; do not regenerate the production lock on Windows.

Read the [setup guide](../docs/EXPERIMENT-SETUP.md) before deployment. `/alert` and incident Q&A use separate bearer tokens. `REQUIRE_HUMAN_APPROVAL=true` downgrades actions to notification, and the Kubernetes Role independently denies writes. The approval API is not connected to an execution path.
