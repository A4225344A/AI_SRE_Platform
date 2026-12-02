import type { AskEntry } from '../types'
import type { Labeler } from '../types'
import { PanelTitle } from './PanelTitle'
import { AlertTriangle } from 'lucide-react'
import { Sparkles } from 'lucide-react'
import { useState } from 'react'

export function IncidentAskBox({ labels, incidentId }: { labels: Labeler; incidentId: number }) {
  const [question, setQuestion] = useState('')
  const [entries, setEntries] = useState<AskEntry[]>([])
  const [state, setState] = useState<'idle' | 'pending' | 'error'>('idle')
  const [error, setError] = useState('')

  // Only answers from this incident's stored record — the ai-agent backend has no tool-calling capability here,
  // so this isn't a general chatbot; it can't answer questions about other incidents or live system state.
  const ask = async () => {
    const trimmed = question.trim()
    if (!trimmed || state === 'pending') return
    setState('pending')
    setError('')
    try {
      // Deliberately uses GET: CloudFront's /api/* only allows GET/HEAD/OPTIONS, so POST would be rejected with a native 403 at the edge.
      const response = await fetch(`/api/v1/incidents/${incidentId}/ask?question=${encodeURIComponent(trimmed)}`)
      if (!response.ok) {
        const detail = await response.text().catch(() => '')
        throw new Error(`HTTP ${response.status}${detail ? ` - ${detail}` : ''}`)
      }
      const body = (await response.json()) as { answer: string }
      setEntries((prev) => [...prev, { question: trimmed, answer: body.answer }])
      setQuestion('')
      setState('idle')
    } catch (caught) {
      setState('error')
      setError(caught instanceof Error ? caught.message : 'Request failed')
    }
  }

  return (
    <div className="ask-panel">
      <PanelTitle labels={labels} kickerKey="incident.askKicker" titleKey="incident.askTitle" />
      <p className="muted-note">{labels.node('incident.askScope')}</p>

      {entries.length > 0 && (
        <div className="ask-history">
          {entries.map((entry, index) => (
            <div className="ask-entry" key={index}>
              <p className="ask-question"><strong>{labels.text('incident.askYou')}</strong> {entry.question}</p>
              <p className="ask-answer"><Sparkles size={14} /><span><strong>{labels.text('incident.askAgent')}</strong> {entry.answer}</span></p>
            </div>
          ))}
        </div>
      )}

      <div className="ask-input-row">
        <input
          type="text"
          value={question}
          maxLength={500}
          placeholder={labels.text('incident.askPlaceholder')}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter') void ask()
          }}
          disabled={state === 'pending'}
        />
        <button className="primary-button" type="button" disabled={state === 'pending' || question.trim().length === 0} onClick={() => void ask()}>
          {labels.node(state === 'pending' ? 'incident.askSending' : 'incident.askSend')}
        </button>
      </div>
      {state === 'error' && <p className="error-message" role="alert"><AlertTriangle size={16} />{labels.node('incident.askFailed', { error })}</p>}
    </div>
  )
}
