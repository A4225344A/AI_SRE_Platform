import { sampleApprovals } from '../api/demo'
import { ApiBadge } from '../components/ApiBadge'
import { ExecutionPlanPanel } from '../components/ExecutionPlanPanel'
import { PageHeader } from '../components/PageHeader'
import { PageSkeleton } from '../components/PageSkeleton'
import { PanelTitle } from '../components/PanelTitle'
import { SegmentedControl } from '../components/SegmentedControl'
import { StatusPill } from '../components/StatusPill'
import { useApiResource } from '../hooks/useApiResource'
import { fmtDur } from '../lib/format'
import { formatDateTime } from '../lib/format'
import type { ApprovalStatus } from '../types'
import type { Labeler } from '../types'
import { ArrowUpRight } from 'lucide-react'
import { Clock3 } from 'lucide-react'
import { GitPullRequest } from 'lucide-react'
import { ListOrdered } from 'lucide-react'
import { ShieldCheck } from 'lucide-react'
import { useMemo } from 'react'
import { useState } from 'react'

export function ApprovalsPage({ labels }: { labels: Labeler }) {
  const [approvalStatus, setApprovalStatus] = useState<ApprovalStatus>('pending')
  const [expandedPlanId, setExpandedPlanId] = useState<number | null>(null)
  const fallbackApprovals = useMemo(
    () => ({
      status: approvalStatus,
      approvals: approvalStatus === 'pending' || approvalStatus === 'all' ? sampleApprovals.approvals : [],
    }),
    [approvalStatus],
  )
  const state = useApiResource(`/api/v1/approvals?status=${approvalStatus}`, fallbackApprovals, 'sources.approvalQueue')

  if (state.status === 'loading') return <PageSkeleton panels={2} />

  const data = state.data

  return (
    <div className="page">
      <PageHeader
        labels={labels}
        eyebrowKey="approvals.eyebrow"
        titleKey="approvals.title"
        descriptionKey="approvals.description"
        side={<ApiBadge labels={labels} state={state} />}
      />

      <section className="panel">
        <div className="approval-toolbar">
          <PanelTitle labels={labels} kickerKey="approvals.queue" titleKey="approvals.history" meta={`${data.approvals.length} items`} />
          <SegmentedControl
            ariaLabel={labels.text('approvals.statusFilter')}
            icon={<GitPullRequest size={15} />}
            value={approvalStatus}
            options={[
              { value: 'pending', label: labels.text('approvals.statusPending') },
              { value: 'approved', label: labels.text('approvals.statusApproved') },
              { value: 'rejected', label: labels.text('approvals.statusRejected') },
              { value: 'expired', label: labels.text('approvals.statusExpired') },
              { value: 'all', label: labels.text('approvals.statusAll') },
            ]}
            onChange={(next) => setApprovalStatus(next as ApprovalStatus)}
          />
        </div>
        {data.approvals.length === 0 ? (
          <div className="empty-approvals">
            <ShieldCheck size={22} />
            <span>{labels.node('approvals.empty')}</span>
          </div>
        ) : (
          <div className="approval-list">
            {data.approvals.map((approval) => (
              <article className="approval-card" key={approval.id}>
                <div className="approval-head">
                  <div>
                    <span className="section-kicker">#{approval.id} {approval.kind}</span>
                    <h2>{approval.action ?? labels.text('needs.noPayload')}</h2>
                  </div>
                  <StatusPill labels={labels} status={approval.status} />
                </div>
                <div className="approval-meta">
                  <span><Clock3 size={14} />{fmtDur(approval.waiting_seconds, labels)}</span>
                  <span>{labels.node('approvals.requestedBy', { actor: approval.requested_by })}</span>
                  <span>{labels.node('approvals.expires', { time: formatDateTime(approval.expires_at) })}</span>
                  {approval.decided_by ? <span>{labels.node('approvals.decidedBy', { actor: approval.decided_by })}</span> : null}
                </div>
                {approval.decision_note || approval.base_commit_sha || approval.pr_url ? (
                  <div className="approval-details">
                    {approval.decision_note ? <span>{labels.node('approvals.decisionNote', { note: approval.decision_note })}</span> : null}
                    {approval.base_commit_sha ? <code>{approval.base_commit_sha}</code> : null}
                    {approval.pr_url ? (
                      <a className="pr-link" href={approval.pr_url} target="_blank" rel="noreferrer">
                        <GitPullRequest size={13} />
                        {labels.node('approvals.linkedPr', { number: approval.pr_number ?? '?' })}
                        <ArrowUpRight size={13} />
                      </a>
                    ) : null}
                  </div>
                ) : null}
                <pre className="approval-payload">{JSON.stringify(approval.payload, null, 2)}</pre>
                <button
                  className="link-button plan-toggle"
                  type="button"
                  aria-expanded={expandedPlanId === approval.id}
                  onClick={() => setExpandedPlanId((current) => (current === approval.id ? null : approval.id))}
                >
                  <ListOrdered size={14} />
                  {labels.node(expandedPlanId === approval.id ? 'approvals.hidePlan' : 'approvals.viewPlan')}
                </button>
                {expandedPlanId === approval.id ? <ExecutionPlanPanel labels={labels} approvalId={approval.id} /> : null}
                <div className="approval-note">
                  <ShieldCheck size={15} />
                  <span>{labels.node('approvals.readOnlyGuard')}</span>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}
