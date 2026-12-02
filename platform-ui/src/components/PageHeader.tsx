import type { Labeler } from '../types'
import type { ReactNode } from 'react'

export function PageHeader({ labels, eyebrowKey, eyebrowOptions, titleKey, titleText, descriptionKey, side }: { labels: Labeler; eyebrowKey: string; eyebrowOptions?: Record<string, unknown>; titleKey?: string; titleText?: string; descriptionKey: string; side?: ReactNode }) {
  return (
    <div className="page-header">
      <div>
        <span className="section-kicker">{labels.node(eyebrowKey, eyebrowOptions)}</span>
        <h1>{titleText ?? (titleKey ? labels.node(titleKey) : null)}</h1>
        <p>{labels.node(descriptionKey)}</p>
      </div>
      {side}
    </div>
  )
}
