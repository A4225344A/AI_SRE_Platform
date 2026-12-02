import type { Labeler } from '../types'
import type { ServiceAttention } from '../types'
import { AlertTriangle } from 'lucide-react'
import { Clock3 } from 'lucide-react'
import { XCircle } from 'lucide-react'

export function ServiceAttentionCard({ labels, item }: { labels: Labeler; item: ServiceAttention }) {
  const Icon = item.status === 'failing' ? XCircle : item.status === 'stale' ? Clock3 : AlertTriangle
  return (
    <div className={`attention-card ${item.status}`}>
      <span><Icon size={14} />{labels.node(`overview.serviceStatus.${item.status}`)}</span>
      <strong>{item.service}</strong>
      <small>{item.checks}</small>
      <small>{labels.node('overview.cardMeta', { time: item.checkedAgo, owner: item.owner })}</small>
    </div>
  )
}
