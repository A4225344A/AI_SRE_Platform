import { sampleAuditLog } from '../api/demo'
import { ApiBadge } from '../components/ApiBadge'
import { PageHeader } from '../components/PageHeader'
import { PageSkeleton } from '../components/PageSkeleton'
import { PanelTitle } from '../components/PanelTitle'
import { useApiResource } from '../hooks/useApiResource'
import { formatDateTime } from '../lib/format'
import type { Labeler } from '../types'
import { Clock3 } from 'lucide-react'
import { ShieldCheck } from 'lucide-react'

export function AuditLogPage({ labels }: { labels: Labeler }) {
  const state = useApiResource('/api/v1/audit-log?limit=50', sampleAuditLog, 'sources.auditLog')

  if (state.status === 'loading') return <PageSkeleton panels={1} />

  const data = state.data

  return (
    <div className="page">
      <PageHeader
        labels={labels}
        eyebrowKey="audit.eyebrow"
        titleKey="audit.title"
        descriptionKey="audit.description"
        side={<ApiBadge labels={labels} state={state} />}
      />

      <section className="panel">
        <PanelTitle labels={labels} kickerKey="audit.activity" titleKey="audit.recent" meta={`${data.audit_log.length} items`} />
        {data.audit_log.length === 0 ? (
          <div className="empty-approvals">
            <ShieldCheck size={22} />
            <span>{labels.node('audit.empty')}</span>
          </div>
        ) : (
          <div className="audit-list">
            {data.audit_log.map((entry) => (
              <article className="approval-card audit-card" key={entry.id}>
                <div className="approval-head">
                  <div>
                    <span className="section-kicker">#{entry.id} {formatDateTime(entry.at)}</span>
                    <h2>{entry.verb}</h2>
                  </div>
                  <span className="readonly-pill"><ShieldCheck size={14} />{labels.node('audit.readOnly')}</span>
                </div>
                <div className="approval-meta">
                  <span><Clock3 size={14} />{formatDateTime(entry.at)}</span>
                  <span>{labels.node('audit.actor', { actor: entry.actor })}</span>
                  {entry.trace_id ? <span>{labels.node('audit.trace', { trace: entry.trace_id })}</span> : null}
                </div>
                <div className="audit-object">
                  <span className="section-kicker">{labels.node('audit.object')}</span>
                  <code>{entry.object}</code>
                </div>
                <pre className="approval-payload">{JSON.stringify({ before: entry.before, after: entry.after }, null, 2)}</pre>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}
