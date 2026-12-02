import type { EnrichedNeed } from '../types'
import type { Labeler } from '../types'
import { NeedRow } from './NeedRow'
import { ShieldCheck } from 'lucide-react'
import type { ReactNode } from 'react'

export function WorkGroup({ labels, title, items, navigate, emptyKey }: { labels: Labeler; title: ReactNode | null; items: EnrichedNeed[]; navigate: (href: string) => void; emptyKey: string }) {
  return (
    <div className="work-list">
      {title ? <span className="work-list-title">{title}</span> : null}
      {items.length === 0 ? (
        <div className="empty-approvals compact">
          <ShieldCheck size={20} />
          <span>{labels.node(emptyKey)}</span>
        </div>
      ) : (
        items.map((item) => <NeedRow labels={labels} item={item} key={`${item.kind}:${item.id ?? item.service ?? 'global'}`} navigate={navigate} />)
      )}
    </div>
  )
}
