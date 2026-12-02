import type { Labeler } from '../types'

export function PanelTitle({ labels, kickerKey, titleKey, meta }: { labels: Labeler; kickerKey: string; titleKey: string; meta?: string }) {
  return (
    <div className="panel-header">
      <div><span className="section-kicker">{labels.node(kickerKey)}</span><h2>{labels.node(titleKey)}</h2></div>
      {meta ? <small>{meta}</small> : null}
    </div>
  )
}
