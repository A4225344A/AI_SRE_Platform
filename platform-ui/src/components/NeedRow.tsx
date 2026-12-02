import { needLabelKeys } from '../api/config'
import { fmtDur } from '../lib/format'
import type { Labeler } from '../types'
import type { NeedYou } from '../types'
import { AlertTriangle } from 'lucide-react'
import { ArrowUpRight } from 'lucide-react'

export function NeedRow({ labels, item, navigate }: { labels: Labeler; item: NeedYou; navigate: (href: string) => void }) {
  const meta = needLabelKeys[item.kind] ?? { key: item.kind, className: 'neutral', icon: AlertTriangle }
  const Icon = meta.icon

  return (
    <div className="need-row">
      <span className={`need-kind ${meta.className}`}><Icon size={14} />{labels.node(meta.key)}</span>
      <div>
        <strong>{item.service ?? labels.text('needs.globalControl')}</strong>
        <small>{item.action ?? labels.text('needs.noPayload')}</small>
        {item.owner_team ? <small className="need-owner">{item.owner_team}</small> : null}
      </div>
      <span className="waiting">{fmtDur(item.waiting_seconds, labels)}</span>
      {item.href ? (
        <button className="link-button" type="button" onClick={() => navigate(item.href!)}>{labels.node('common.open')}<ArrowUpRight size={14} /></button>
      ) : (
        <span className="no-link">{labels.node('common.noRoute')}</span>
      )}
    </div>
  )
}
