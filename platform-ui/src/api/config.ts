import type { LogSink } from '../types'
import { AlertTriangle } from 'lucide-react'
import { Database } from 'lucide-react'
import { FileCog } from 'lucide-react'
import { GitPullRequest } from 'lucide-react'

export const writesEnabled = import.meta.env.VITE_ENABLE_WRITES === 'true'

export const needLabelKeys: Record<string, { key: string; className: string; icon: typeof AlertTriangle }> = {
  remediation: { key: 'needs.remediation', className: 'danger', icon: GitPullRequest },
  catalog_gap: { key: 'needs.catalog_gap', className: 'neutral', icon: Database },
  timeline_stale: { key: 'needs.timeline_stale', className: 'warning', icon: AlertTriangle },
  policy_change: { key: 'needs.policy_change', className: 'info', icon: FileCog },
}

export const logSinkOptions: readonly {
  value: LogSink
  labelKey: string
  description: string
  connectionParams: Readonly<Record<string, string>>
}[] = [
  {
    value: 'file',
    labelKey: 'sink.file',
    description: '/var/log/otel/ai-agent.log',
    connectionParams: { path: '/var/log/otel/ai-agent.log' },
  },
  {
    value: 'loki',
    labelKey: 'sink.loki',
    description: 'http://loki:3100/otlp',
    connectionParams: { endpoint: 'http://loki:3100/otlp' },
  },
  {
    value: 'cloudwatch',
    labelKey: 'sink.cloudwatch',
    description: 'ap-northeast-1 /w3/ai-agent',
    connectionParams: {
      region: 'ap-northeast-1',
      log_group_name: '/w3/ai-agent',
      log_stream_name: 'ai-agent',
    },
  },
]
