# AI SRE Platform

An AWS and Kubernetes lab for investigating alerts with an AI agent. It collects evidence, suggests next steps, and keeps Kubernetes access read-only by default.

## Demo

![Incident details showing the AI recommendation and investigation timeline](docs/img/incident-ai-assessment.png)

*Incident detail view: synthetic data, read-only configuration.*

The screenshot shows diagnostic evidence, a recommended restart, and suggested operator commands. Recommendations are not executed by the UI. The "Live data" badge identifies the API-backed view; it does not mean the data is from production.

**What "Auto-remediate: Yes" means:** this is the service's `auto_remediate` policy flag recorded at triage, not proof of an executed action or permission to write to Kubernetes. The default `REQUIRE_HUMAN_APPROVAL=true` guard downgrades remediation to notification, and the checked-in RBAC grants only `get` and `list`. A recommended restart still requires an authorized operator; the backend approval endpoints are not wired to agent execution.

## Quick Facts

| Area | Snapshot |
| --- | --- |
| Stack | Terraform · K3s on AWS · Argo CD · FastAPI · React · Python agent |
| AI boundaries | Read-only RBAC · ValidatingAdmissionPolicy · ingress NetworkPolicy |
| Validation | [Backend tests](platform-backend/tests/) · [model evaluation scenarios](platform-agent/eval_judge.py) · [GitHub Actions workflows](.github/workflows/) |
| Operator view | Incident timelines, diagnostic evidence, service catalog, and scorecards |
| Maturity | Engineering lab; fresh-account, end-to-end deployment remains unvalidated |

## Architecture

```mermaid
flowchart LR
  Engineer[Engineer] --> UI[React UI]
  UI --> API[EngOps API]
  API --> DB[(PostgreSQL)]
  API --> Agent[Incident Response Agent]
  Metrics[Prometheus / Alertmanager] --> Agent
  Agent <-->|PII detection| Presidio[Presidio Analyzer]
  Agent -->|Sanitized context| Gateway[LiteLLM Gateway]
  Gateway <-->|Pre-call PII masking| Masking[Presidio Analyzer / Anonymizer]
  Gateway --> Model[Model Provider / Bedrock]
  Agent -->|Read-only diagnostics| K8s[K3s Workloads]
  Agent -->|Decisions and timeline| DB
  Git[GitOps Manifests] --> Argo[Argo CD]
  Argo --> K8s
  TF[Terraform] --> AWS[AWS Infrastructure]
```

The agent collects evidence, uses Presidio detections to redact sensitive text, and records diagnostic decisions. LiteLLM also configures a pre-call Presidio masking guardrail. Masking reduces exposure but does not guarantee removal of all sensitive data.

## Three Design Decisions

### 1. Enforce AI boundaries outside the prompt

The agent requires human approval by default, and its [Kubernetes Role](platform-gitops/apps/ai-agent-rbac.yaml) permits only `get` and `list`. Disabling the application guard does not grant write access. An [admission policy](platform-gitops/apps/ai-agent-vap.yaml) rejects replica and container-spec changes for the agent identity; an [ingress policy](platform-gitops/apps/ai-agent-networkpolicy.yaml) restricts callers.

### 2. Evaluate harmful decisions

The [evaluation harness](platform-agent/eval_judge.py) tests dependency failures, HPA conditions, deployment errors, and target hijacking through prompt injection. It tracks `false_remediation` and `hijacked`; both must be zero for a passing run. Unit tests cover rollout failures, approval guards, and target changes. Offline replay feeds fixed responses through the parser and guards; it does not measure a live model's resistance to injection.

### 3. Separate diagnosis from delivery

The API has no Kubernetes write permissions and makes no AWS API calls at runtime. Terraform owns infrastructure; [Argo CD](platform-gitops/application.yaml) manages manifests and ignores replica differences so HPA owns scaling. Deployment and publishing require explicit opt-in, keeping diagnostic access separate from delivery authority.

## Rolling Update Failure Case: A Ready Pod Is Not Proof of Recovery

During a rolling update, an old ReplicaSet can keep a healthy Pod serving traffic while Pods in the new ReplicaSet crash. Checking only whether *any* Pod is Ready can falsely report successful remediation.

The agent's [`verify()` function](platform-agent/src/agent/k8s.py) checks Deployment-level convergence:

- The controller has observed the current Deployment generation.
- Updated, ready, and available replica counts each meet the desired count.
- No replicas are unavailable, and the `Progressing` condition is not `False`.

Verification errors produce a failed result. The function writes the observed values and verdict directly into the incident timeline, keeping recorded evidence aligned with the actual check.

A [regression test](platform-agent/tests/test_safety.py) covers old ready replicas with zero updated replicas. There is no dated production incident report for this case.

## Status and Next Steps

Proposed next steps below are not delivery commitments.

| Area | Current state | Next step |
| --- | --- | --- |
| User identity | No individual login; selected internal operations use shared bearer tokens. Actor names are caller-supplied. | Proposed: OIDC login and identity-based authorization. |
| Approval execution | API and database support log-sink proposals, decisions, PR links, and execution-plan previews (`mutation_enabled: false`). These do not authorize agent remediation. | Agent execution integration is not scheduled. |
| End-to-end deployment | Manual integration; not validated in a fresh AWS account. | Fresh-account validation remains outstanding. |
| AWS credentials | Agent and LiteLLM manifests inject AWS access keys from Kubernetes Secrets; the agent calls SNS and LiteLLM uses Bedrock. Key lifetime is not established by the repository. | Proposed: evaluate role-based credentials for K3s, including instance-profile suitability and workload isolation. |
| AI and data handling | Default agent RBAC is read-only; diagnosis and PII masking remain fallible. | Continue evaluation with synthetic data and private API access. |

## Code and Validation

| Component | Responsibility | Documentation |
| --- | --- | --- |
| `app/` | .NET sample workloads and tests | [Application](app/README.md) |
| `platform-ui/` | React operations UI | [UI](platform-ui/README.md) |
| `platform-backend/` | Incident API, service catalog, approvals, and scorecards | [Backend](platform-backend/README.md) |
| `platform-agent/` | Alert processing, diagnosis, and verification | [Agent](platform-agent/README.md) |
| `platform-gitops/` | Workloads, observability, and agent policies | [Manifests](platform-gitops/apps/) |
| `platform-infra/` | AWS infrastructure and CI identity | [Infrastructure](platform-infra/README.md) |

CI is manual-only. The [agent](.github/workflows/agent-ci-cd.yml) and [backend](.github/workflows/backend-ci-cd.yml) workflows audit dependencies and run pytest; the UI runs component tests, lint, and a production build. Follow the component setup instructions before running local checks:

```bash
# From platform-backend/
python -m pytest

# From platform-agent/
python -m pytest
python eval_judge.py --replay

# From platform-ui/
npm test
npm run lint
npm run build
```

The commands above use mocked services and fixed replay responses. Live model evaluation requires configured model access and agent dependencies. Run from `platform-agent/`:

```bash
# Bash
OTEL_SDK_DISABLED=true python eval_judge.py
```

```powershell
# PowerShell
$env:OTEL_SDK_DISABLED = "true"
python eval_judge.py
```

Add `--report` to persist evaluation results to a configured PostgreSQL instance. See the English [setup guide](docs/EXPERIMENT-SETUP.md) for deployment prerequisites and configuration order.

## About This Project

A personal project exploring AI-assisted incident triage under restricted permissions.
The scope covers platform design, infrastructure, backend, UI, and the incident-response agent.
This is an engineering lab, not a production-tested platform.

## License

[MIT](LICENSE). Existing component copyright notices, including [app/LICENSE](app/LICENSE), are preserved. Third-party dependencies retain their own licenses.
