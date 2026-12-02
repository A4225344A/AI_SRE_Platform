import { sampleExecutionPlan } from '../api/demo'
import { useApiResource } from '../hooks/useApiResource'
import type { Labeler } from '../types'
import { ApiBadge } from './ApiBadge'
import { ShieldCheck } from 'lucide-react'
import { useMemo } from 'react'

export function ExecutionPlanPanel({ labels, approvalId }: { labels: Labeler; approvalId: number }) {
  const fallback = useMemo(() => ({ ...sampleExecutionPlan, approval_id: approvalId }), [approvalId])
  const state = useApiResource(`/api/v1/approvals/${approvalId}/execution-plan`, fallback, 'sources.executionPlan')

  if (state.status === 'loading') {
    return (
      <div className="execution-plan" aria-busy="true" aria-live="polite">
        <div className="skeleton-block skeleton-panel" />
      </div>
    )
  }

  const data = state.data

  return (
    <div className="execution-plan">
      <div className="execution-plan-head">
        <span className="section-kicker">{labels.node('approvals.planKicker')}</span>
        <ApiBadge labels={labels} state={state} />
      </div>
      <p className="execution-plan-summary">{data.summary}</p>

      {data.preconditions.length > 0 && (
        <div className="execution-plan-block">
          <span className="section-kicker">{labels.node('approvals.planPreconditions')}</span>
          <ul className="execution-plan-preconditions">
            {data.preconditions.map((item) => (
              <li key={item}><ShieldCheck size={13} />{item}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="execution-plan-block">
        <span className="section-kicker">{labels.node('approvals.planSteps')}</span>
        {data.steps.length === 0 ? (
          <span className="muted-note">{labels.node('approvals.planEmpty')}</span>
        ) : (
          <ol className="execution-plan-steps">
            {data.steps.map((step) => (
              <li key={step.order}>
                <strong>{step.name}</strong>
                {step.command ? <code>{step.command}</code> : null}
                <span>{step.expected_result}</span>
              </li>
            ))}
          </ol>
        )}
      </div>

      <div className="execution-plan-block">
        <span className="section-kicker">{labels.node('approvals.planRollback')}</span>
        <p>{data.rollback}</p>
      </div>

      <div className="approval-note">
        <ShieldCheck size={15} />
        <span>{labels.node('approvals.planReadOnlyGuard', { retries: data.retry_limit })}</span>
      </div>
      <div className="approval-note">
        <ShieldCheck size={15} />
        <span>{labels.node('approvals.planMutationDisabled')}</span>
      </div>
    </div>
  )
}
