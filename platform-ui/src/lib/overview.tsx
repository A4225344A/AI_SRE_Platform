import type { EnrichedNeed } from '../types'
import type { Labeler } from '../types'
import type { NeedYou } from '../types'
import type { RecentIncident } from '../types'
import type { ScorecardLatest } from '../types'
import type { ServiceAttention } from '../types'
import type { ServiceCatalogEntry } from '../types'
import { fmtDur } from './format'
import { scorePercent } from './format'
import { secondsSince } from './format'
import type { ReactNode } from 'react'

export function serviceOwnerLookup(services: ServiceCatalogEntry[]): Map<string, { owner_team: string | null; owner_email: string | null }> {
  return new Map(services.map((service) => [service.service, { owner_team: service.owner_team, owner_email: service.owner_email }]))
}

export function enrichNeeds(items: NeedYou[], owners: Map<string, { owner_team: string | null; owner_email: string | null }>): EnrichedNeed[] {
  return items.map((item) => {
    const owner = item.service ? owners.get(item.service) : undefined
    return {
      ...item,
      owner_team: item.owner_team ?? owner?.owner_team ?? null,
      owner_email: item.owner_email ?? owner?.owner_email ?? null,
    }
  })
}

export function matchesOperator(item: EnrichedNeed, operatorName: string): boolean {
  const normalized = operatorName.trim().toLowerCase()
  if (!normalized) return false
  return [item.owner_team, item.owner_email]
    .filter((value): value is string => Boolean(value))
    .some((value) => value.toLowerCase().includes(normalized))
}

export function isStalledWork(item: NeedYou): boolean {
  return item.kind === 'timeline_stale' || (item.waiting_seconds !== null && item.waiting_seconds >= 24 * 60 * 60)
}

export function serviceAttentionTiles(scorecard: ScorecardLatest, owners: Map<string, { owner_team: string | null; owner_email: string | null }>, labels: Labeler): ServiceAttention[] {
  const scoreAge = scorecard.evaluated_at ? secondsSince(scorecard.evaluated_at) : null
  const scorecardStale = scoreAge !== null && scoreAge >= 3 * 60 * 60
  return scorecard.services
    .map((service) => {
      const percent = scorePercent(service.passed, service.total)
      const status: ServiceAttention['status'] = percent === null || (scorecardStale && percent !== 100)
        ? 'stale'
        : percent >= 100
          ? 'passing'
          : percent <= 50
            ? 'failing'
            : 'at_risk'
      const owner = owners.get(service.service)
      return {
        service: service.service,
        status,
        checks: percent === null
          ? labels.text('overview.noResult')
          : labels.text('overview.checkSummary', { passed: Math.max(service.total - service.passed, 0), total: service.total }),
        owner: owner?.owner_team ?? owner?.owner_email ?? labels.text('services.noOwner'),
        checkedAgo: scoreAge === null ? labels.text('common.unknownAge') : fmtDur(scoreAge, labels),
        failedChecks: Math.max(service.total - service.passed, 0),
        passPercent: percent,
      }
    })
    .sort((a, b) => serviceStatusRank(a.status) - serviceStatusRank(b.status)
      || b.failedChecks - a.failedChecks
      || (a.passPercent ?? 101) - (b.passPercent ?? 101)
      || a.service.localeCompare(b.service))
}

export function serviceStatusRank(status: ServiceAttention['status']): number {
  if (status === 'failing') return 0
  if (status === 'at_risk') return 1
  if (status === 'stale') return 2
  return 3
}

export function systemConclusion(labels: Labeler, attentionTiles: ServiceAttention[], needsNow: number, stalledCount: number): ReactNode {
  const failingCount = attentionTiles.filter((item) => item.status === 'failing').length
  const atRiskCount = attentionTiles.filter((item) => item.status === 'at_risk').length
  if (failingCount > 0) return labels.node('overview.conclusionFailing', { failing: failingCount, atRisk: atRiskCount })
  if (needsNow > 0) return labels.node('overview.conclusionWork', { count: needsNow })
  if (stalledCount > 0) return labels.node('overview.conclusionStalled', { count: stalledCount })
  return labels.node('overview.conclusionClear')
}

export function systemConclusionDetail(labels: Labeler, incident: RecentIncident | undefined, attentionTiles: ServiceAttention[], windowLabel: string): ReactNode {
  const firstProblem = attentionTiles.find((item) => item.status !== 'passing')
  if (firstProblem) return labels.node('overview.conclusionServiceDetail', { service: firstProblem.service, owner: firstProblem.owner, checked: firstProblem.checkedAgo })
  if (incident) return labels.node('overview.conclusionIncidentDetail', { service: incident.service, alert: incident.alertname ?? incident.status, window: windowLabel })
  return labels.node('overview.conclusionClearDetail', { window: windowLabel })
}
