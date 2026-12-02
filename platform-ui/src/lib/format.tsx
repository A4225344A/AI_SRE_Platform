import type { Labeler } from '../types'
import type { RouteState } from '../types'
import { CheckCircle2 } from 'lucide-react'
import { Clock3 } from 'lucide-react'
import { RefreshCw } from 'lucide-react'
import { Sparkles } from 'lucide-react'
import { XCircle } from 'lucide-react'

export function routeFromPath(pathname: string): RouteState {
  const incident = pathname.match(/^\/incidents\/([^/]+)$/)
  if (incident) return { name: 'incident', id: decodeURIComponent(incident[1]) }
  if (pathname === '/approvals') return { name: 'approvals' }
  if (pathname === '/audit-log') return { name: 'audit' }
  if (pathname === '/settings/log-sink') return { name: 'settings' }
  if (pathname === '/services') return { name: 'services' }
  return { name: 'overview' }
}

export function fmtDur(seconds: number | null, labels: Labeler): string {
  if (seconds === null || !Number.isFinite(seconds) || seconds < 0) return labels.text('common.unknownAge')
  if (seconds < 60) return labels.mode === 'zh' ? `${Math.floor(seconds)}秒` : `${Math.floor(seconds)}s`
  if (seconds < 3600) return labels.mode === 'zh' ? `${Math.floor(seconds / 60)}分鐘` : `${Math.floor(seconds / 60)}m`
  return labels.mode === 'zh' ? `${Math.floor(seconds / 3600)}小時` : `${Math.floor(seconds / 3600)}h`
}

export function secondsSince(isoTime: string): number {
  const timestamp = Date.parse(isoTime)
  if (Number.isNaN(timestamp)) return 0
  return Math.max(0, Math.floor((Date.now() - timestamp) / 1000))
}

export function stepKey(step: string): string {
  return `steps.${step}`
}

export function operatorInitials(name: string): string {
  const letters = name.trim().match(/[A-Za-z0-9一-鿿]/g)
  if (!letters || letters.length === 0) return '?'
  return letters.slice(0, 2).join('').toUpperCase()
}

export function formatDateTime(isoTime: string): string {
  const timestamp = Date.parse(isoTime)
  if (Number.isNaN(timestamp)) return 'Unknown'
  return new Intl.DateTimeFormat('en-US', { month: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit' }).format(timestamp)
}

export function scorePercent(passed: number, total: number): number | null {
  if (!Number.isFinite(total) || total <= 0) return null
  return Math.round((passed / total) * 100)
}

export function detailToText(detail: unknown): string {
  if (detail === null || detail === undefined) return 'No detail'
  if (typeof detail === 'string') return detail
  try {
    return JSON.stringify(detail)
  } catch {
    return 'Unserializable detail'
  }
}

export function timelineIcon(step: string) {
  if (step === 'judged') return <Sparkles size={14} />
  if (step === 'failed') return <XCircle size={14} />
  if (step === 'verified') return <CheckCircle2 size={14} />
  if (step === 'remediated') return <RefreshCw size={14} />
  return <Clock3 size={14} />
}
