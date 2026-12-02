import type { GuardDetail } from '../types'
import type { HumanizedStep } from '../types'
import type { JudgedDetail } from '../types'
import type { Labeler } from '../types'
import type { RecommendationStep } from '../types'
import type { StepBadge } from '../types'
import type { TimelineItem } from '../types'
import { detailToText } from './format'
import { fmtDur } from './format'

export function judgedDetailFromTimeline(timeline: TimelineItem[]): JudgedDetail | null {
  const judged = timeline.find((item) => item.step === 'judged')
  if (!judged || typeof judged.detail !== 'object' || judged.detail === null) return null
  return judged.detail as JudgedDetail
}

export function guardDetailFromTimeline(timeline: TimelineItem[]): GuardDetail | null {
  const guarded = timeline.find((item) => item.step === 'guarded')
  if (!guarded || typeof guarded.detail !== 'object' || guarded.detail === null) return null
  return guarded.detail as GuardDetail
}

export function actionLabelKey(action: unknown): string {
  if (action === 'restart') return 'incident.actionRestart'
  if (action === 'rollback') return 'incident.actionRollback'
  return 'incident.actionNotifyOnly'
}

export function incidentRecommendationSteps(labels: Labeler, service: string, judged: JudgedDetail | null, guard: GuardDetail | null): RecommendationStep[] {
  if (!judged) return [{ text: labels.text('incident.recommendationWaitForJudgment'), commands: [] }]

  const reason = typeof judged.reason === 'string' ? judged.reason.toLowerCase() : ''
  const action = typeof judged.action === 'string' ? judged.action : ''
  const guardText = [
    guard?.downgraded_by,
    guard?.tier_policy,
    guard?.l2_policy,
    guard?.human_approval_required,
    guard?.circuit_open,
  ].map((value) => String(value ?? '').toLowerCase()).join(' ')
  const combined = `${reason} ${guardText}`
  const deploymentName = shellSingleQuote(service)
  const namespacePlaceholder = '<namespace>'
  const deploymentPlaceholder = '<deployment>'
  const steps: RecommendationStep[] = []

  if (combined.includes('404') || combined.includes('not found') || combined.includes('deployment')) {
    steps.push({
      text: labels.text('incident.recommendationCheckTarget'),
      commands: [
        `kubectl get deployment -A | grep ${deploymentName}`,
        `kubectl get pods -A | grep ${deploymentName}`,
      ],
    })
    steps.push({
      text: labels.text('incident.recommendationCheckAccess'),
      commands: [
        'kubectl auth can-i get deployments --all-namespaces',
        'kubectl auth can-i get events --all-namespaces',
        `kubectl get events -A --field-selector involvedObject.name=${service}`,
      ],
    })
  }

  if (combined.includes('tier-0') || combined.includes('human') || combined.includes('approval') || guard?.human_approval_required === true) {
    steps.push({
      text: labels.text('incident.recommendationEscalateOwner'),
      commands: [
        `kubectl get deployment ${deploymentPlaceholder} -n ${namespacePlaceholder} -o wide`,
        `kubectl describe deployment ${deploymentPlaceholder} -n ${namespacePlaceholder}`,
      ],
    })
  }

  if (action === 'restart' || action === 'rollback') {
    const mutationCommand = action === 'rollback'
      ? `kubectl rollout undo deployment/${deploymentPlaceholder} -n ${namespacePlaceholder}`
      : `kubectl rollout restart deployment/${deploymentPlaceholder} -n ${namespacePlaceholder}`
    steps.push({
      text: labels.text('incident.recommendationPrepareApproval', { action: labels.text(actionLabelKey(action)) }),
      commands: [mutationCommand],
    })
    steps.push({
      text: labels.text('incident.recommendationVerifyAfterAction'),
      commands: [
        `kubectl rollout status deployment/${deploymentPlaceholder} -n ${namespacePlaceholder}`,
        `kubectl get pods -n ${namespacePlaceholder} -l app=${deploymentPlaceholder}`,
      ],
    })
  }

  if (action === 'notify_only' || steps.length === 0) {
    steps.push({
      text: labels.text('incident.recommendationManualReview'),
      commands: [
        `kubectl describe deployment ${deploymentPlaceholder} -n ${namespacePlaceholder}`,
        `kubectl get events -n ${namespacePlaceholder} --sort-by=.lastTimestamp`,
      ],
    })
  }

  return dedupeRecommendationSteps(steps)
}

export function dedupeRecommendationSteps(steps: RecommendationStep[]): RecommendationStep[] {
  const seen = new Set<string>()
  return steps.filter((step) => {
    if (seen.has(step.text)) return false
    seen.add(step.text)
    return true
  })
}

export function shellSingleQuote(value: string): string {
  return `'${value.replaceAll("'", "'\"'\"'")}'`
}

export function guardExplanation(labels: Labeler, guard: GuardDetail | null): string {
  if (!guard || !guard.downgraded_by) return labels.text('incident.guardClear')
  if (typeof guard.tier_policy === 'string' && guard.tier_policy) return guard.tier_policy
  if (typeof guard.l2_policy === 'string' && guard.l2_policy) return guard.l2_policy
  if (guard.downgraded_by === 'target_mismatch') return labels.text('incident.guardReasonTargetMismatch')
  if (guard.downgraded_by === 'human_approval_required') return labels.text('incident.guardReasonHumanApproval')
  if (guard.downgraded_by === 'circuit_breaker') return labels.text('incident.guardReasonCircuitBreaker')
  return labels.text('incident.guardReasonUnknown')
}

export function yesNoUnknown(labels: Labeler, value: unknown): string {
  if (value === true) return labels.text('common.yes')
  if (value === false) return labels.text('common.no')
  return labels.text('common.unknown')
}

export function humanizeStepDetail(labels: Labeler, step: string, detail: unknown): HumanizedStep {
  if (typeof detail !== 'object' || detail === null) {
    return { summary: detailToText(detail), badges: [] }
  }
  const d = detail as Record<string, unknown>
  const badges: StepBadge[] = []

  switch (step) {
    case 'queued': {
      if (d.cooldown === true) {
        const note = typeof d.note === 'string' && d.note ? d.note : null
        const summary = note
          ? labels.text('stepDetails.queuedCooldownWithNote', { note })
          : labels.text('stepDetails.queuedCooldown')
        if (typeof d.cooldown_min === 'number') badges.push({ label: labels.text('stepDetails.badgeCooldown'), value: `${d.cooldown_min}m` })
        return { summary, badges }
      }
      const tier = typeof d.tier === 'number' || typeof d.tier === 'string' ? d.tier : labels.text('common.unknown')
      if ('group_dedup' in d) badges.push({ label: labels.text('stepDetails.badgeDedup'), value: yesNoUnknown(labels, d.group_dedup) })
      if ('auto_remediate' in d) badges.push({ label: labels.text('stepDetails.badgeAutoRemediate'), value: yesNoUnknown(labels, d.auto_remediate) })
      return { summary: labels.text('stepDetails.queuedAccepted', { tier }), badges }
    }
    case 'sanitized': {
      const count = typeof d.entities_masked === 'number' ? d.entities_masked : 0
      if (typeof d.entities_masked === 'number') badges.push({ label: labels.text('stepDetails.badgeMasked'), value: String(d.entities_masked) })
      if (typeof d.protected_resource_matches === 'number') badges.push({ label: labels.text('stepDetails.badgeProtectedMatches'), value: String(d.protected_resource_matches) })
      return {
        summary: labels.text('stepDetails.sanitizedSummary', { count }),
        badges,
        excerpt: typeof d.excerpt === 'string' && d.excerpt ? d.excerpt : undefined,
      }
    }
    case 'events_collected': {
      if (typeof d.entities_masked === 'number') badges.push({ label: labels.text('stepDetails.badgeMasked'), value: String(d.entities_masked) })
      return {
        summary: labels.text('stepDetails.eventsCollectedSummary'),
        badges,
        excerpt: typeof d.excerpt === 'string' && d.excerpt ? d.excerpt : undefined,
      }
    }
    case 'evidence_gathered':
      return { summary: labels.text('stepDetails.evidenceGatheredSummary'), badges: [] }
    case 'retrieved': {
      const hitCount = typeof d.hit_count === 'number' ? d.hit_count : 0
      if (typeof d.keyword_query === 'string' && d.keyword_query) badges.push({ label: labels.text('stepDetails.badgeQuery'), value: d.keyword_query })
      if (Array.isArray(d.hits) && d.hits.length > 0 && typeof d.hits[0] === 'object' && d.hits[0] !== null) {
        const best = d.hits[0] as Record<string, unknown>
        if (typeof best.service === 'string') {
          const score = typeof best.score === 'number' ? ` (${best.score})` : ''
          badges.push({ label: labels.text('stepDetails.badgeBestMatch'), value: `${best.service}${score}` })
        }
      }
      return {
        summary: labels.text(hitCount > 0 ? 'stepDetails.retrievedFound' : 'stepDetails.retrievedNone', { count: hitCount }),
        badges,
      }
    }
    case 'judged': {
      const action = labels.text(actionLabelKey(d.action))
      if (typeof d.model === 'string') badges.push({ label: labels.text('stepDetails.badgeModel'), value: d.model })
      if (typeof d.input_tokens === 'number' && typeof d.output_tokens === 'number') {
        badges.push({ label: labels.text('stepDetails.badgeTokens'), value: `${d.input_tokens}/${d.output_tokens}` })
      }
      if (typeof d.cost_usd === 'number') badges.push({ label: labels.text('stepDetails.badgeCost'), value: `$${d.cost_usd.toFixed(4)}` })
      return {
        summary: labels.text('stepDetails.judgedSummary', { action }),
        badges,
        excerpt: typeof d.reason === 'string' && d.reason ? d.reason : undefined,
      }
    }
    case 'guarded': {
      if ('target_match' in d) badges.push({ label: labels.text('stepDetails.badgeTargetMatch'), value: yesNoUnknown(labels, d.target_match) })
      if ('human_approval_required' in d) badges.push({ label: labels.text('stepDetails.badgeHumanApproval'), value: yesNoUnknown(labels, d.human_approval_required) })
      if ('circuit_open' in d) badges.push({ label: labels.text('stepDetails.badgeCircuitOpen'), value: yesNoUnknown(labels, d.circuit_open) })
      if (d.still_firing !== null && d.still_firing !== undefined) badges.push({ label: labels.text('stepDetails.badgeStillFiring'), value: yesNoUnknown(labels, d.still_firing) })
      if (typeof d.downgraded_to === 'string' && d.downgraded_to) badges.push({ label: labels.text('stepDetails.badgeDowngradedTo'), value: d.downgraded_to })
      return { summary: guardExplanation(labels, d as GuardDetail), badges }
    }
    case 'remediated': {
      const action = typeof d.action === 'string' ? d.action : labels.text('common.unknown')
      const target = typeof d.target === 'string' ? d.target : labels.text('common.unknown')
      badges.push({ label: labels.text('stepDetails.badgeTarget'), value: target })
      return { summary: labels.text('stepDetails.remediatedSummary', { action, target }), badges }
    }
    case 'verified': {
      const passed = d.passed === true
      if (typeof d.ready_replicas === 'number' && typeof d.desired_replicas === 'number') {
        badges.push({ label: labels.text('stepDetails.badgeReady'), value: `${d.ready_replicas}/${d.desired_replicas}` })
      }
      if (typeof d.waited_seconds === 'number') badges.push({ label: labels.text('stepDetails.badgeWaited'), value: fmtDur(d.waited_seconds, labels) })
      if (typeof d.available_replicas === 'number') badges.push({ label: labels.text('stepDetails.badgeAvailable'), value: String(d.available_replicas) })
      if (typeof d.unavailable_replicas === 'number') badges.push({ label: labels.text('stepDetails.badgeUnavailable'), value: String(d.unavailable_replicas) })
      return {
        summary: labels.text(passed ? 'stepDetails.verifiedPassed' : 'stepDetails.verifiedFailed'),
        badges,
        excerpt: !passed && typeof d.progressing_reason === 'string' && d.progressing_reason ? d.progressing_reason : undefined,
      }
    }
    case 'written_back': {
      const outcome = typeof d.outcome === 'string' ? d.outcome : labels.text('common.unknown')
      const inRag = d.in_rag === true
      if ('in_rag' in d) badges.push({ label: labels.text('stepDetails.badgeInRag'), value: yesNoUnknown(labels, d.in_rag) })
      return { summary: labels.text(inRag ? 'stepDetails.writtenBackInRag' : 'stepDetails.writtenBackSummary', { outcome }), badges }
    }
    case 'failed':
      return {
        summary: labels.text('stepDetails.failedSummary'),
        badges: [],
        excerpt: typeof d.error === 'string' && d.error ? d.error : undefined,
      }
    default:
      return { summary: detailToText(detail), badges: [] }
  }
}
