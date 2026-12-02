import type { Labeler } from '../types'

export function StatusPill({ labels, status }: { labels: Labeler; status: string }) {
  const key = status === 'timeline_stale' ? 'status.stalled' : `status.${status}`
  const normalized = status === 'timeline_stale' ? 'running' : status
  return <span className={`status-pill ${normalized}`}>{labels.node(key)}</span>
}
