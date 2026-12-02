import type { AccuracyStats } from '../types'
import type { ApprovalExecutionPlan } from '../types'
import type { ApprovalListData } from '../types'
import type { AuditLogListData } from '../types'
import type { IncidentDetail } from '../types'
import type { OverviewData } from '../types'
import type { ScorecardLatest } from '../types'
import type { ServiceCatalogList } from '../types'

export const sampleOverview: OverviewData = {
  counters_computed_at: '2026-08-28T11:31:04Z',
  window_hours: 24,
  counters: {
    alerts: 18,
    l0_absorbed: 11,
    l0_absorbed_is_estimate: true,
    ai_diagnosed: 7,
    auto_remediated: 4,
    notify_only: 3,
    verified: 3,
    verify_failed: 1,
    skipped_cooldown: 2,
  },
  needs_you: [
    { id: 41, kind: 'remediation', service: 'payments-api', action: 'rollback', waiting_seconds: 720, href: '/incidents/922', owner_team: 'payments-core', owner_email: 'payments-oncall@example.com' },
    { id: 922, kind: 'timeline_stale', service: 'auth-api', action: null, waiting_seconds: 420, href: '/incidents/922', owner_team: 'identity-team', owner_email: 'identity-oncall@example.com' },
    { id: 12, kind: 'policy_change', service: null, action: 'log_sink', waiting_seconds: 60, href: '/approvals', owner_team: null, owner_email: null },
    { id: null, kind: 'catalog_gap', service: 'billing-api', action: null, waiting_seconds: null, href: null, owner_team: null, owner_email: null },
  ],
  recent: [
    { id: 922, service: 'auth-api', alertname: 'HighErrorRate', status: 'running', started_at: '2026-08-28T08:00:00+08:00' },
    { id: 918, service: 'orders-api', alertname: 'LatencyP95', status: 'verified', started_at: '2026-08-28T07:34:00+08:00' },
    { id: 914, service: 'payments-api', alertname: 'RollbackRequired', status: 'notify_only', started_at: '2026-08-28T06:22:00+08:00' },
  ],
}

export const sampleScorecardLatest: ScorecardLatest = {
  scorecard_id: 'selfheal-readiness',
  name: 'Self-heal readiness',
  evaluated_at: null,
  services: [
    { service: 'inventory-api', checks: { catalog_entry: true, metrics_scraped: null }, passed: 1, total: 2 },
    { service: 'orders-api', checks: { catalog_entry: true, metrics_scraped: true }, passed: 2, total: 2 },
    { service: 'payments-api', checks: { catalog_entry: true, metrics_scraped: null }, passed: 1, total: 2 },
    { service: 'users-api', checks: { catalog_entry: true, metrics_scraped: true }, passed: 2, total: 2 },
  ],
  totals: { passed: 6, total: 8, percent: 75 },
}

export const sampleApprovals: ApprovalListData = {
  status: 'pending',
  approvals: [
    {
      id: 1,
      kind: 'policy_change',
      service: null,
      action: 'log_sink',
      payload: {
        sink_type: 'cloudwatch',
        connection_params: { region: 'ap-northeast-1', log_group: '/w3/ai-agent' },
      },
      incident_id: null,
      trace_id: null,
      status: 'pending',
      pr_number: null,
      pr_url: null,
      base_commit_sha: null,
      requested_by: 'lab-ui',
      requested_at: '2026-09-01T22:21:27.952918Z',
      expires_at: '2026-09-02T22:21:27.952918Z',
      decided_by: null,
      decided_at: null,
      decision_note: null,
      waiting_seconds: 34,
    },
  ],
}

export const sampleAuditLog: AuditLogListData = {
  audit_log: [
    {
      id: 10,
      at: '2026-09-02T21:42:00Z',
      actor: 'operator',
      verb: 'secret.rotate',
      object: 'default/platform-secrets/engops-decision-token',
      before: null,
      after: {
        sha256: '3f4b2d9a8b3b4b9ef5e25a1f3c9e6b7df1c9d8292f4d5f948e6f424a9f1c2d3e',
        storage: 'kubernetes-secret',
        purpose: 'engops approval decision endpoint',
      },
      trace_id: null,
    },
  ],
}

export const sampleExecutionPlan: ApprovalExecutionPlan = {
  approval_id: 1,
  kind: 'policy_change',
  action: 'log_sink',
  status: 'pending',
  summary: 'Preview policy_change/log_sink to cloudwatch (log_group=/w3/ai-agent, region=ap-northeast-1).',
  preconditions: [
    'approval status must still be pending',
    'operator must use the internal decision endpoint with ENGOPS_DECISION_TOKEN',
    'CloudFront public entry remains read-only and must not allow POST mutation',
  ],
  steps: [
    { order: 1, name: 'Create GitOps change', command: null, expected_result: 'A pull request changes only the log sink manifest or configuration.' },
    { order: 2, name: 'Review bounded diff', command: null, expected_result: 'Reviewer confirms the diff is limited to the approved log sink target.' },
    { order: 3, name: 'Merge and sync', command: 'argocd app sync platform-apps', expected_result: 'ArgoCD applies the merged GitOps state.' },
    { order: 4, name: 'Verify log route', command: null, expected_result: 'otel-collector and ai-agent stay ready and logs arrive at the approved sink.' },
  ],
  retry_limit: 2,
  rollback: 'Revert the GitOps commit or PR, sync platform-apps, and record the rollback in audit_log.',
  requires_human_decision: true,
  mutation_enabled: false,
}

export const sampleIncident: IncidentDetail = {
  id: 922,
  service: 'auth-api',
  started_at: '2026-08-28T08:00:00+08:00',
  timeline_stale: true,
  agent_log_url: null,
  owner_team: 'identity-team',
  owner_email: 'identity-oncall@example.com',
  escalation_email: 'identity-escalate@example.com',
  timeline: [
    { at: '2026-08-28T08:00:05+08:00', step: 'queued', detail: { cooldown: false, group_dedup: true, tier: 2, auto_remediate: true } },
    { at: '2026-08-28T08:00:11+08:00', step: 'sanitized', detail: { entities_masked: 2, protected_resource_matches: 0, masked_spans: [], excerpt: 'HighErrorRate on auth-api: 5xx rate 12% over the last 5 minutes.', log_query_url: null } },
    { at: '2026-08-28T08:00:18+08:00', step: 'evidence_gathered', detail: { node: { ready: true }, deps: { orders_api: 'healthy' }, hpa: null } },
    { at: '2026-08-28T08:00:29+08:00', step: 'retrieved', detail: { keyword_query: 'HighErrorRate auth-api', hit_count: 1, hits: [{ service: 'auth-api', summary: 'HighErrorRate after deploy', resolution: 'notify_only, self-resolved', score: 0.8123 }] } },
    { at: '2026-08-28T08:01:03+08:00', step: 'judged', detail: { model: 'jp.anthropic.claude-haiku-4-5-20251001-v1:0', input_tokens: 812, output_tokens: 96, cost_usd: 0.0021, action: 'notify_only', reason: 'Error rate elevated but within the service tier policy; escalating to on-call instead of auto-remediating.' } },
    { at: '2026-08-28T08:01:05+08:00', step: 'guarded', detail: { target_match: true, l2_policy: null, tier_policy: null, human_approval_required: true, circuit_open: false, still_firing: true, downgraded_to: 'notify_only', downgraded_by: 'human_approval_required' } },
    { at: '2026-08-28T08:01:06+08:00', step: 'written_back', detail: { outcome: 'notify_only', in_rag: false } },
  ],
}

export const sampleAccuracy: AccuracyStats = { service: 'auth-api', verified: 0, failed: 0, notify_only: 0, remediation_rate: null }

export const sampleServiceCatalog: ServiceCatalogList = {
  services: [
    {
      service: 'orders-api',
      display_name: 'Orders API',
      owner_team: 'platform-core',
      owner_email: 'core@example.com',
      escalation_email: 'core-escalate@example.com',
      tier: 1,
      auto_remediate: true,
      runbook_url: 'https://runbooks.example.com/orders-api',
      last_deploy_at: '2026-08-27T09:12:00+08:00',
      depends_on: ['payments-api'],
      log_url: 'https://logs.example.com/search?service=orders-api',
    },
    {
      service: 'payments-api',
      display_name: 'Payments API',
      owner_team: 'payments-core',
      owner_email: 'payments-oncall@example.com',
      escalation_email: 'payments-escalate@example.com',
      tier: 1,
      auto_remediate: false,
      runbook_url: 'https://runbooks.example.com/payments-api',
      last_deploy_at: '2026-08-26T14:03:00+08:00',
      depends_on: [],
      log_url: 'https://logs.example.com/search?service=payments-api',
    },
    {
      service: 'auth-api',
      display_name: 'Auth API',
      owner_team: 'identity-team',
      owner_email: 'identity-oncall@example.com',
      escalation_email: null,
      tier: 2,
      auto_remediate: true,
      runbook_url: null,
      last_deploy_at: null,
      depends_on: ['orders-api'],
      log_url: null,
    },
  ],
}
