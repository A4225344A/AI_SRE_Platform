import type { ReactNode } from 'react'

export type RouteState =
  | { name: 'overview' }
  | { name: 'incident'; id: string }
  | { name: 'approvals' }
  | { name: 'audit' }
  | { name: 'settings' }
  | { name: 'services' }

export type LanguageMode = 'en' | 'zh' | 'both'

export type ThemeMode = 'light' | 'dark'

export type ApprovalStatus = 'pending' | 'approved' | 'rejected' | 'expired' | 'all'

export type WorkFilter = 'assigned' | 'team' | 'all'

export type Counters = {
  alerts: number
  l0_absorbed: number
  l0_absorbed_is_estimate: boolean
  ai_diagnosed: number
  auto_remediated: number
  notify_only: number
  verified: number
  verify_failed: number
  skipped_cooldown: number
}

export type NeedYou = {
  id: number | null
  kind: string
  service: string | null
  action: string | null
  waiting_seconds: number | null
  href: string | null
  owner_team: string | null
  owner_email: string | null
}

export type RecentIncident = {
  id: number
  service: string
  alertname?: string
  status: string
  started_at: string
}

export type OverviewData = {
  counters_computed_at: string
  window_hours: number
  counters: Counters
  needs_you: NeedYou[]
  recent: RecentIncident[]
}

export type SearchServiceResult = {
  service: string
  display_name: string | null
  owner_team: string | null
  owner_email: string | null
}

export type ServiceCatalogEntry = {
  service: string
  display_name: string | null
  owner_team: string | null
  owner_email: string | null
  escalation_email: string | null
  tier: number | null
  auto_remediate: boolean | null
  runbook_url: string | null
  last_deploy_at: string | null
  depends_on: string[] | null
  log_url: string | null
}

export type ServiceCatalogList = {
  services: ServiceCatalogEntry[]
}

export type SearchIncidentResult = {
  id: number
  service: string
  alertname: string | null
  status: string
  started_at: string
}

export type SearchResults = {
  query: string
  services: SearchServiceResult[]
  incidents: SearchIncidentResult[]
}

export type ScorecardServiceResult = {
  service: string
  checks: Record<string, unknown>
  passed: number
  total: number
}

export type ScorecardLatest = {
  scorecard_id: string
  name: string
  evaluated_at: string | null
  services: ScorecardServiceResult[]
  totals: {
    passed: number
    total: number
    percent: number | null
  }
}

export type ApprovalItem = {
  id: number
  kind: string
  service: string | null
  action: string | null
  payload: Record<string, unknown>
  incident_id: number | null
  trace_id: string | null
  status: string
  pr_number: number | null
  pr_url: string | null
  base_commit_sha: string | null
  requested_by: string
  requested_at: string
  expires_at: string
  decided_by: string | null
  decided_at: string | null
  decision_note: string | null
  waiting_seconds: number
}

export type ApprovalListData = {
  status: string
  approvals: ApprovalItem[]
}

export type AuditLogItem = {
  id: number
  at: string
  actor: string
  verb: string
  object: string
  before: Record<string, unknown> | null
  after: Record<string, unknown> | null
  trace_id: string | null
}

export type AuditLogListData = {
  audit_log: AuditLogItem[]
}

export type ExecutionPlanStep = {
  order: number
  name: string
  command: string | null
  expected_result: string
}

export type ApprovalExecutionPlan = {
  approval_id: number
  kind: string
  action: string | null
  status: string
  summary: string
  preconditions: string[]
  steps: ExecutionPlanStep[]
  retry_limit: number
  rollback: string
  requires_human_decision: boolean
  mutation_enabled: boolean
}

export type TimelineItem = {
  at: string
  step: string
  detail: unknown
}

export type IncidentDetail = {
  id: number
  service: string
  started_at: string
  timeline: TimelineItem[]
  timeline_stale: boolean
  agent_log_url: string | null
  owner_team: string | null
  owner_email: string | null
  escalation_email: string | null
}

export type AccuracyStats = {
  service: string
  verified: number
  failed: number
  notify_only: number
  remediation_rate: number | null
}

export type LogSink = 'cloudwatch' | 'loki' | 'file'

export type AsyncState<T> =
  | { status: 'loading'; data: T; error: null; fallback: boolean; source: string }
  | { status: 'ready'; data: T; error: null; fallback: boolean; source: string }
  | { status: 'error'; data: T; error: string; fallback: true; source: string }

export type Labeler = {
  mode: LanguageMode
  node: (key: string, options?: Record<string, unknown>) => ReactNode
  text: (key: string, options?: Record<string, unknown>) => string
}

export type EnrichedNeed = NeedYou & {
  owner_team: string | null
  owner_email: string | null
}

export type ServiceAttention = {
  service: string
  status: 'failing' | 'at_risk' | 'stale' | 'passing'
  checks: string
  owner: string
  checkedAgo: string
  failedChecks: number
  passPercent: number | null
}

export type RecommendationStep = {
  text: string
  commands: string[]
}

export type AskEntry = { question: string; answer: string }

export type JudgedDetail = { action?: unknown; reason?: unknown }

export type GuardDetail = {
  downgraded_by?: unknown
  tier_policy?: unknown
  l2_policy?: unknown
  human_approval_required?: unknown
  circuit_open?: unknown
}

export type StepBadge = { label: string; value: string }

export type HumanizedStep = { summary: string; badges: StepBadge[]; excerpt?: string }
