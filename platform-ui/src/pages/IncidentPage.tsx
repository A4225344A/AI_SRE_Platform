import { sampleAccuracy } from '../api/demo'
import { sampleIncident } from '../api/demo'
import { ApiBadge } from '../components/ApiBadge'
import { IncidentAskBox } from '../components/IncidentAskBox'
import { PageHeader } from '../components/PageHeader'
import { PageSkeleton } from '../components/PageSkeleton'
import { PanelTitle } from '../components/PanelTitle'
import { RecommendationPanel } from '../components/RecommendationPanel'
import { StatusPill } from '../components/StatusPill'
import { TimelineStep } from '../components/TimelineStep'
import { useApiResource } from '../hooks/useApiResource'
import { fmtDur } from '../lib/format'
import { formatDateTime } from '../lib/format'
import { secondsSince } from '../lib/format'
import { stepKey } from '../lib/format'
import { actionLabelKey } from '../lib/incident'
import { guardDetailFromTimeline } from '../lib/incident'
import { guardExplanation } from '../lib/incident'
import { incidentRecommendationSteps } from '../lib/incident'
import { judgedDetailFromTimeline } from '../lib/incident'
import type { Labeler } from '../types'
import { AlertTriangle } from 'lucide-react'
import { ArrowUpRight } from 'lucide-react'
import { CheckCircle2 } from 'lucide-react'
import { Clock3 } from 'lucide-react'
import { Gauge } from 'lucide-react'
import { Server } from 'lucide-react'
import { Sparkles } from 'lucide-react'
import { XCircle } from 'lucide-react'
import { useMemo } from 'react'

export function IncidentPage({ labels, incidentId }: { labels: Labeler; incidentId: string }) {
  const fallbackIncident = useMemo(
    () => ({ ...sampleIncident, id: Number.parseInt(incidentId, 10) || sampleIncident.id }),
    [incidentId],
  )
  const state = useApiResource(`/api/v1/incidents/${encodeURIComponent(incidentId)}`, fallbackIncident, 'sources.incidentDetail')
  const data = state.data
  const last = data.timeline.length > 0 ? data.timeline[data.timeline.length - 1] : null
  const staleAnchorAt = last?.at ?? data.started_at
  const staleAnchorLabel = last ? labels.text(stepKey(last.step)) : labels.text('incident.incidentCreated')
  const sinceLast = secondsSince(staleAnchorAt)

  const fallbackAccuracy = useMemo(() => ({ ...sampleAccuracy, service: data.service }), [data.service])
  const accuracy = useApiResource(`/api/v1/accuracy?service=${encodeURIComponent(data.service)}`, fallbackAccuracy, 'sources.accuracy')
  const judgedDetail = judgedDetailFromTimeline(data.timeline)
  const guardDetail = guardDetailFromTimeline(data.timeline)
  const recommendationSteps = incidentRecommendationSteps(labels, data.service, judgedDetail, guardDetail)

  if (state.status === 'loading') return <PageSkeleton panels={2} />

  return (
    <div className="page">
      <PageHeader
        labels={labels}
        eyebrowKey="incident.eyebrow"
        eyebrowOptions={{ id: data.id }}
        titleText={data.service}
        descriptionKey="incident.description"
        side={<ApiBadge labels={labels} state={state} />}
      />

      <div className="incident-summary">
        <StatusPill labels={labels} status={data.timeline_stale ? 'timeline_stale' : 'running'} />
        <span><Clock3 size={14} />{labels.node('incident.started', { time: formatDateTime(data.started_at) })}</span>
        <span><Server size={14} />{data.timeline.length} steps</span>
      </div>

      <RecommendationPanel labels={labels} judged={judgedDetail} steps={recommendationSteps} />

      <div className="incident-layout">
        <section className="timeline-panel">
          <PanelTitle labels={labels} kickerKey="incident.timeline" titleKey="incident.investigation" meta={data.timeline_stale ? labels.text('status.stalled') : labels.text('status.running')} />

          {data.timeline.length === 0 ? (
            <div className="empty-timeline">
              <Clock3 size={20} />
              <div>
                <strong>{labels.node('incident.noEvents')}</strong>
                <p>{labels.node('incident.noEventsDescription')}</p>
              </div>
            </div>
          ) : (
            <div className="timeline">
              {data.timeline.map((item) => (
                <TimelineStep labels={labels} item={item} key={`${item.at}:${item.step}`} />
              ))}
            </div>
          )}

          {data.timeline_stale && (
            <div className="stale-callout">
              <AlertTriangle size={19} />
              <div>
                <h3>{labels.node('incident.stalledAfter', { step: staleAnchorLabel })}</h3>
                <p>{labels.node('incident.stalledDescription', { duration: fmtDur(sinceLast, labels) })}</p>
                {data.agent_log_url ? (
                  <a href={data.agent_log_url} target="_blank" rel="noreferrer">{labels.node('incident.openAgentLogs')} <ArrowUpRight size={14} /></a>
                ) : (
                  <span className="muted-note">{labels.node('incident.noLogLink')}</span>
                )}
              </div>
            </div>
          )}

          <IncidentAskBox labels={labels} incidentId={data.id} />
        </section>

        <aside className="detail-panel">
          <div className="side-card">
            <span className="section-kicker">{labels.node('incident.ownership')}</span>
            {data.owner_team ? (
              <>
                <strong>{data.owner_team}</strong>
                {data.owner_email ? <p><a href={`mailto:${data.owner_email}`}>{data.owner_email}</a></p> : null}
                {data.escalation_email ? <p>{labels.node('incident.escalationContact', { email: data.escalation_email })}</p> : null}
              </>
            ) : (
              <p>{labels.node('incident.ownerUnknown')}</p>
            )}
          </div>

          <div className="side-card">
            <span className="section-kicker">{labels.node('incident.aiAssessment')}</span>
            {judgedDetail ? (
              <>
                <div className="assessment-score">
                  <Sparkles size={20} />
                  <strong>{labels.node(actionLabelKey(judgedDetail.action))}</strong>
                </div>
                <p>{typeof judgedDetail.reason === 'string' ? judgedDetail.reason : labels.node('incident.aiNoReason')}</p>
              </>
            ) : (
              <p>{labels.node('incident.aiNoJudgment')}</p>
            )}
          </div>

          <div className="side-card">
            <span className="section-kicker">{labels.node('incident.guardChecks')}</span>
            <p>{guardExplanation(labels, guardDetail)}</p>
          </div>

          <div className="side-card">
            <span className="section-kicker">{labels.node('incident.trackRecord')}</span>
            <div className="assessment-score">
              <Gauge size={20} />
              <strong>{accuracy.data.remediation_rate !== null ? `${Math.round(accuracy.data.remediation_rate * 100)}%` : 'N/A'}</strong>
            </div>
            {accuracy.data.remediation_rate !== null ? (
              <p>{labels.node('incident.trackRecordSummary', { verified: accuracy.data.verified, failed: accuracy.data.failed, notifyOnly: accuracy.data.notify_only })}</p>
            ) : (
              <p>{labels.node('incident.trackRecordEmpty', { service: data.service })}</p>
            )}
          </div>

          <div className="side-card">
            <span className="section-kicker">{labels.node('incident.accessBoundary')}</span>
            <ul className="boundary-list">
              <li><CheckCircle2 size={15} />{labels.node('incident.k8sReadOnly')}</li>
              <li><XCircle size={15} />{labels.node('incident.noRawLogs')}</li>
              <li><XCircle size={15} />{labels.node('incident.noRetriage')}</li>
            </ul>
          </div>
        </aside>
      </div>
    </div>
  )
}
