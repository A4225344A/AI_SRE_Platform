import type { ReactNode } from 'react'

export function ActionMetric({ label, value, detail, tone }: { label: ReactNode; value: number; detail: ReactNode; tone: 'default' | 'warning' | 'danger' }) {
  return (
    <div className={`action-metric ${tone}`}>
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{detail}</small>
    </div>
  )
}
