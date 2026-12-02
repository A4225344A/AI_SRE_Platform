import { sampleOverview } from '../api/demo'
import { sampleScorecardLatest } from '../api/demo'
import { sampleServiceCatalog } from '../api/demo'
import { ActionMetric } from '../components/ActionMetric'
import { ApiBadge } from '../components/ApiBadge'
import { PageSkeleton } from '../components/PageSkeleton'
import { SegmentedControl } from '../components/SegmentedControl'
import { ServiceAttentionCard } from '../components/ServiceAttentionCard'
import { WorkGroup } from '../components/WorkGroup'
import { useApiResource } from '../hooks/useApiResource'
import { fmtDur } from '../lib/format'
import { secondsSince } from '../lib/format'
import { enrichNeeds } from '../lib/overview'
import { isStalledWork } from '../lib/overview'
import { matchesOperator } from '../lib/overview'
import { serviceAttentionTiles } from '../lib/overview'
import { serviceOwnerLookup } from '../lib/overview'
import { systemConclusion } from '../lib/overview'
import { systemConclusionDetail } from '../lib/overview'
import type { Labeler } from '../types'
import type { ScorecardLatest } from '../types'
import type { WorkFilter } from '../types'
import { ArrowUpRight } from 'lucide-react'
import { CheckCircle2 } from 'lucide-react'
import { Clock3 } from 'lucide-react'
import { useState } from 'react'

// TODO: MTTR trend needs a backend endpoint.
export function OverviewPage({ labels, navigate, operatorName, windowHours, setWindowHours }: { labels: Labeler; navigate: (href: string) => void; operatorName: string; windowHours: number; setWindowHours: (value: number) => void }) {
  const state = useApiResource(`/api/v1/overview?window_hours=${windowHours}`, sampleOverview, 'sources.overview')
  const scorecardState = useApiResource('/api/v1/scorecards/selfheal-readiness/latest', sampleScorecardLatest, 'sources.scorecard')
  const catalogState = useApiResource('/api/v1/service-catalog', sampleServiceCatalog, 'sources.serviceCatalog')
  const [workFilter, setWorkFilter] = useState<WorkFilter>('assigned')

  if (state.status === 'loading') return <PageSkeleton panels={3} />

  const data = state.data
  const counters = data.counters
  const scorecard: ScorecardLatest = scorecardState.status === 'ready'
    ? scorecardState.data
    : { scorecard_id: 'selfheal-readiness', name: '', evaluated_at: null, services: [], totals: { passed: 0, total: 0, percent: null } }
  const catalog = catalogState.status === 'ready' ? catalogState.data.services : []
  const windowLabel = windowHours >= 24 && windowHours % 24 === 0 ? `${windowHours / 24}d` : `${windowHours}h`
  const ownerLookup = serviceOwnerLookup(catalog)
  const workItems = enrichNeeds(data.needs_you, ownerLookup)
  const assignedItems = workItems.filter((item) => matchesOperator(item, operatorName))
  const teamItems = workItems.filter((item) => item.owner_team !== null || item.owner_email !== null)
  const scopedItems = workFilter === 'assigned'
    ? (assignedItems.length > 0 ? assignedItems : workItems)
    : workFilter === 'team'
      ? teamItems
      : workItems
  const activeItems = scopedItems.filter((item) => !isStalledWork(item))
  const stalledItems = scopedItems.filter(isStalledWork)
  const needsNow = workItems.filter((item) => !isStalledWork(item)).length
  const stalledCount = workItems.filter(isStalledWork).length
  const runningCount = data.recent.filter((incident) => incident.status === 'running').length
  const serviceTiles = serviceAttentionTiles(scorecard, ownerLookup, labels)
  const attentionTiles = serviceTiles.filter((item) => item.status !== 'passing')
  const passingCount = serviceTiles.filter((item) => item.status === 'passing').length
  const topIncident = data.recent.find((incident) => incident.status === 'running') ?? data.recent[0]
  const summaryTone = attentionTiles.some((item) => item.status === 'failing') || counters.verify_failed > 0
    ? 'danger'
    : stalledCount > 0 || needsNow > 0
      ? 'warning'
      : 'success'

  return (
    <div className="page workbench-page">
      <section className={`workbench-summary ${summaryTone}`}>
        <div>
          <span className="section-kicker">{labels.node('overview.eyebrow')}</span>
          <h1>{systemConclusion(labels, attentionTiles, needsNow, stalledCount)}</h1>
          <p>{systemConclusionDetail(labels, topIncident, attentionTiles, windowLabel)}</p>
        </div>
        {topIncident ? (
          <button className="summary-action" type="button" onClick={() => navigate(`/incidents/${topIncident.id}`)}>
            {labels.node('overview.viewIncident')}
            <ArrowUpRight size={15} />
          </button>
        ) : <ApiBadge labels={labels} state={state} />}
      </section>

      <section className="workbench-metrics" aria-label="Action-oriented operations metrics">
        <ActionMetric label={labels.node('overview.needsYouNow')} value={needsNow} detail={labels.node('overview.needsYouDetail')} tone={needsNow > 0 ? 'danger' : 'default'} />
        <ActionMetric label={labels.node('overview.waitingOnVerify')} value={runningCount + counters.verify_failed} detail={labels.node('overview.waitingDetail')} tone={runningCount + counters.verify_failed > 0 ? 'warning' : 'default'} />
        <ActionMetric label={labels.node('overview.stalledOver24h')} value={stalledCount} detail={labels.node('overview.stalledDetail')} tone={stalledCount > 0 ? 'warning' : 'default'} />
      </section>

      <section className="attention-section" aria-label="Services needing attention">
        <div className="section-row">
          <div>
            <h2>{labels.node('overview.needsAttention')}</h2>
            <p>{labels.node('overview.needsAttentionMeta', { time: scorecard.evaluated_at ? fmtDur(secondsSince(scorecard.evaluated_at), labels) : labels.text('common.unknownAge') })}</p>
          </div>
          <span>{labels.node('overview.sortedBySeverity')}</span>
        </div>

        {scorecardState.status !== 'ready' ? (
          <div className="posture-empty">
            <span>{labels.node('overview.noScorecardResults')}</span>
          </div>
        ) : attentionTiles.length === 0 ? (
          <div className="passing-row">
            <CheckCircle2 size={16} />
            <strong>{labels.node('overview.allPassing', { count: passingCount })}</strong>
          </div>
        ) : (
          <>
            <div className="attention-grid">
              {attentionTiles.slice(0, 3).map((item) => (
                <ServiceAttentionCard labels={labels} item={item} key={item.service} />
              ))}
            </div>
            {passingCount > 0 ? (
              <div className="passing-row">
                <CheckCircle2 size={16} />
                <strong>{labels.node('overview.servicesPassing', { count: passingCount })}</strong>
                <button className="link-button" type="button" onClick={() => navigate('/services')}>{labels.node('overview.showAll')}</button>
              </div>
            ) : null}
          </>
        )}
      </section>

      <section className="open-work-section">
        <div className="section-row">
          <div>
            <h2>{labels.node('overview.openWork')}</h2>
            <p>{labels.node('overview.openWorkMeta', { count: activeItems.length })}</p>
            {workFilter === 'assigned' && assignedItems.length === 0 ? <p className="filter-note">{labels.node('overview.noAssignedFallback', { operator: operatorName })}</p> : null}
          </div>
          <span>{labels.node('overview.syncedAgo', { time: fmtDur(secondsSince(data.counters_computed_at), labels) })}</span>
        </div>

        <div className="work-filter-row" aria-label={labels.text('overview.workScope')}>
          <button className={workFilter === 'assigned' ? 'selected' : ''} type="button" onClick={() => setWorkFilter('assigned')}>{labels.node('overview.assignedToYou')}</button>
          <button className={workFilter === 'team' ? 'selected' : ''} type="button" onClick={() => setWorkFilter('team')}>{labels.node('overview.myTeam')}</button>
          <button className={workFilter === 'all' ? 'selected' : ''} type="button" onClick={() => setWorkFilter('all')}>{labels.node('overview.allMonitored', { count: catalog.length || scorecard.services.length })}</button>
        </div>

        <WorkGroup labels={labels} title={labels.node('overview.needsYouNow')} items={activeItems} navigate={navigate} emptyKey="overview.noMatchingWork" />
        <details className="work-details" open={stalledItems.length > 0}>
          <summary>
            <span>{labels.node('overview.stalledGroup', { count: stalledItems.length })}</span>
            <small>{labels.node('overview.stalledGroupMeta')}</small>
          </summary>
          <WorkGroup labels={labels} title={null} items={stalledItems} navigate={navigate} emptyKey="overview.noStalledWork" />
        </details>
      </section>

      <section className="activity-strip">
        <div>
          <span>{labels.node('overview.windowedActivity', { window: windowLabel })}</span>
          <strong>{labels.node('overview.activitySummary', { alerts: counters.alerts, diagnosed: counters.ai_diagnosed, notifyOnly: counters.notify_only, autoFixed: counters.auto_remediated })}</strong>
          {counters.l0_absorbed_is_estimate ? <small>{labels.node('overview.l0Inline', { count: counters.l0_absorbed })}</small> : null}
        </div>
        <SegmentedControl
          ariaLabel={labels.text('overview.activityWindow')}
          icon={<Clock3 size={15} />}
          value={String(windowHours)}
          options={[
            { value: '1', label: '1h' },
            { value: '6', label: '6h' },
            { value: '24', label: '24h' },
            { value: '168', label: '7d' },
          ]}
          onChange={(next) => setWindowHours(Number(next))}
        />
      </section>
    </div>
  )
}
