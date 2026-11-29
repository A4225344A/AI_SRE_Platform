# EngOps API

[English](README.md) | [繁體中文](README.zh-TW.md)

> Architecture experiment requiring manual configuration. Read the [project overview](../README.md) and [setup constraints](../docs/EXPERIMENT-SETUP.md) first. Cloud operations and image publishing are disabled by default.

A standalone backend for the EngOps control plane. It aggregates existing W3 Postgres data and exposes REST reads, log-destination change proposals, and scorecard-evaluation triggers; at runtime it never calls AWS APIs and holds no Kubernetes write permissions.

## Running locally

Requires Python 3.12+ and a reachable PostgreSQL instance. Apply `migrations/001_engops.sql` first, then set `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, and `PGPASSWORD`.

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install --require-hashes -r requirements.lock
.venv\Scripts\python -m uvicorn app.main:app --reload
```

`requirements.lock` is a hash-pinned lock file generated from `requirements.in` via pip-tools; change dependency versions in `requirements.in`.

**Do not regenerate this file locally (especially on Windows).** The `Dockerfile`/CI run on Linux + Python 3.12, and pip-compile resolves dependencies for whatever machine it runs on -- on Windows it would additionally resolve Windows-only packages (`colorama`, `tzdata`) and miss the Linux-only `uvloop`. The resulting lock file would pass every local test, only to break when CI re-resolves and compares it, in a way that's hard to trace back to "different operating system."

After changing a dependency, push the change and manually trigger the root `.github/workflows/backend-sync-requirements-lock.yml` (Actions tab -> platform-backend Sync requirements.lock -> Run workflow) -- it regenerates the lock file in a Linux + Python 3.12 environment matching the `Dockerfile` exactly and commits the result back automatically.

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install --require-hashes -r requirements.lock
.venv\Scripts\python -m pip check
.venv\Scripts\python -m pip install pip-audit==2.10.1
.venv\Scripts\python -m pip_audit -r requirements.lock
```

Read-only endpoints: `GET /healthz`, `GET /readyz`, `GET /metrics`, `GET /api/v1/overview`, `GET /api/v1/incidents/{id}`.

`POST /api/v1/scorecards/{id}/evaluate` requires `Authorization: Bearer $ENGOPS_API_TOKEN`. `POST /api/v1/approvals` is currently reachable only through a private, port-forwarded path; `requested_by` can be supplied by the caller (it defaults to `lab-ui` when omitted). There is no real login-based authentication yet, so `requested_by`/`decided_by` remain unauthenticated free-form input strings for now.

Kubernetes/K3s deployment manifests live in the same monorepo, under [`platform-gitops/apps/engops-api/`](../platform-gitops/apps/engops-api/), managed by ArgoCD; this directory holds only the application code and database migrations.

## Testing

```powershell
.venv\Scripts\python -m pytest
```
