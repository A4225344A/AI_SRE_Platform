import { formatDateTime } from '../lib/format'
import { stepKey } from '../lib/format'
import { timelineIcon } from '../lib/format'
import { humanizeStepDetail } from '../lib/incident'
import type { Labeler } from '../types'
import type { TimelineItem } from '../types'
import { useState } from 'react'

export function TimelineStep({ labels, item }: { labels: Labeler; item: TimelineItem }) {
  const [showRaw, setShowRaw] = useState(false)
  const humanized = humanizeStepDetail(labels, item.step, item.detail)

  return (
    <div className="timeline-item">
      <div className="timeline-marker">{timelineIcon(item.step)}</div>
      <div className="timeline-content">
        <div className="timeline-title">
          <strong>{labels.node(stepKey(item.step))}</strong>
          <time>{formatDateTime(item.at)}</time>
        </div>
        <p>{humanized.summary}</p>
        {humanized.badges.length > 0 && (
          <div className="timeline-badges">
            {humanized.badges.map((badge, index) => (
              <span className="timeline-badge" key={`${badge.label}:${index}`}><strong>{badge.label}</strong>{badge.value}</span>
            ))}
          </div>
        )}
        {humanized.excerpt ? <p className="timeline-excerpt">{humanized.excerpt}</p> : null}
        <button type="button" className="link-button raw-toggle" onClick={() => setShowRaw((value) => !value)} aria-expanded={showRaw}>
          {labels.node(showRaw ? 'stepDetails.hideRaw' : 'stepDetails.viewRaw')}
        </button>
        {showRaw && <pre className="approval-payload">{JSON.stringify(item.detail, null, 2)}</pre>}
      </div>
    </div>
  )
}
