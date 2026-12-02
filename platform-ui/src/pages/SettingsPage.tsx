import { logSinkOptions } from '../api/config'
import { writesEnabled } from '../api/config'
import { PageHeader } from '../components/PageHeader'
import { PanelTitle } from '../components/PanelTitle'
import type { Labeler } from '../types'
import type { LogSink } from '../types'
import { AlertTriangle } from 'lucide-react'
import { CheckCircle2 } from 'lucide-react'
import { GitPullRequest } from 'lucide-react'
import { ShieldCheck } from 'lucide-react'
import { XCircle } from 'lucide-react'
import { useState } from 'react'

export function SettingsPage({ labels }: { labels: Labeler }) {
  const [sink, setSink] = useState<LogSink>('file')
  const [submitState, setSubmitState] = useState<'idle' | 'pending' | 'success' | 'error'>('idle')
  const [error, setError] = useState('')
  const selected = logSinkOptions.find((option) => option.value === sink) ?? logSinkOptions[0]

  const submit = async () => {
    setSubmitState('pending')
    setError('')
    try {
      const response = await fetch('/api/v1/approvals', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          kind: 'policy_change',
          action: 'log_sink',
          payload: {
            sink_type: sink,
            connection_params: { ...selected.connectionParams },
          },
        }),
      })

      if (!response.ok) {
        const detail = await response.text().catch(() => '')
        throw new Error(`HTTP ${response.status}${detail ? ` - ${detail}` : ''}`)
      }
      setSubmitState('success')
    } catch (caught) {
      setSubmitState('error')
      setError(caught instanceof Error ? caught.message : 'Request failed')
    }
  }

  return (
    <div className="page">
      <PageHeader
        labels={labels}
        eyebrowKey="settings.eyebrow"
        titleKey="settings.title"
        descriptionKey="settings.description"
        side={<span className="readonly-pill"><ShieldCheck size={14} />{labels.node(writesEnabled ? 'settings.privateWriteMode' : 'settings.readOnly')}</span>}
      />

      <div className="settings-layout">
        <section className="settings-panel">
          <PanelTitle labels={labels} kickerKey="settings.destination" titleKey="settings.agentRouting" meta={labels.text(writesEnabled ? 'settings.editable' : 'settings.locked')} />

          {writesEnabled ? (
            <>
              <div className="sink-options" role="radiogroup" aria-label="Log sink destination">
                {logSinkOptions.map((option) => (
                  <button className={`sink-option ${sink === option.value ? 'selected' : ''}`} type="button" role="radio" aria-checked={sink === option.value} key={option.value} onClick={() => setSink(option.value)}>
                    <span className="radio-indicator" />
                    <span>
                      <strong>{labels.node(option.labelKey)}</strong>
                      <small>{option.description}</small>
                    </span>
                  </button>
                ))}
              </div>

              <div className="payload-preview">
                <span className="section-kicker">Payload</span>
                <pre>{JSON.stringify({ sink_type: sink, connection_params: selected.connectionParams }, null, 2)}</pre>
              </div>

              <div className="setting-action">
                <p>{labels.node('settings.creates')} <strong>policy_change / log_sink</strong> in <code>/api/v1/approvals</code></p>
                <button className="primary-button" type="button" disabled={submitState === 'pending'} onClick={submit}>
                  <GitPullRequest size={15} />
                  {labels.node(submitState === 'pending' ? 'settings.submitting' : 'settings.createProposal')}
                </button>
              </div>
              {submitState === 'success' && <p className="success-message" role="status"><CheckCircle2 size={16} />{labels.node('settings.proposalCreated')}</p>}
              {submitState === 'error' && <p className="error-message" role="alert"><AlertTriangle size={16} />{labels.node('settings.proposalFailed', { error })}</p>}
            </>
          ) : (
            <div className="readonly-panel">
              <ShieldCheck size={24} />
              <div>
                <h3>{labels.node('settings.writeDisabled')}</h3>
                <p>{labels.node('settings.writeDisabledDescription')}</p>
              </div>
            </div>
          )}
        </section>

        <aside className="policy-panel">
          <span className="section-kicker">{labels.node('common.policy')}</span>
          <h2>{labels.node('settings.controlledWrites')}</h2>
          <p>{labels.node('settings.controlledWritesDescription')}</p>
          <div className="policy-rule"><CheckCircle2 size={15} />{labels.node('settings.sameOrigin')}</div>
          <div className="policy-rule"><CheckCircle2 size={15} />{labels.node('settings.postHidden')}</div>
          <div className="policy-rule"><XCircle size={15} />{labels.node('settings.noApprovalPage')}</div>
        </aside>
      </div>
    </div>
  )
}
