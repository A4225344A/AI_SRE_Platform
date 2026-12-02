import type { AsyncState } from '../types'
import type { Labeler } from '../types'
import { AlertTriangle } from 'lucide-react'
import { CheckCircle2 } from 'lucide-react'
import { Radio } from 'lucide-react'

export function ApiBadge<T>({ labels, state }: { labels: Labeler; state: AsyncState<T> }) {
  if (state.status === 'loading') return <span className="api-badge loading"><Radio size={14} />{labels.node('common.syncing')}</span>
  if (state.fallback) return <span className="api-badge warning" title={state.error ?? undefined}><AlertTriangle size={14} />{labels.node(state.source)}</span>
  return <span className="api-badge ready"><CheckCircle2 size={14} />{labels.node('common.liveData')}</span>
}
