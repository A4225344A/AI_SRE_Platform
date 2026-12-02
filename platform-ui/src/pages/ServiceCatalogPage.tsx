import { sampleServiceCatalog } from '../api/demo'
import { ApiBadge } from '../components/ApiBadge'
import { PageHeader } from '../components/PageHeader'
import { PageSkeleton } from '../components/PageSkeleton'
import { PanelTitle } from '../components/PanelTitle'
import { useApiResource } from '../hooks/useApiResource'
import type { Labeler } from '../types'
import { ArrowUpRight } from 'lucide-react'

export function ServiceCatalogPage({ labels }: { labels: Labeler }) {
  const state = useApiResource('/api/v1/service-catalog', sampleServiceCatalog, 'sources.serviceCatalog')

  if (state.status === 'loading') return <PageSkeleton panels={1} />

  const data = state.data

  return (
    <div className="page">
      <PageHeader
        labels={labels}
        eyebrowKey="services.eyebrow"
        titleKey="services.title"
        descriptionKey="services.description"
        side={<ApiBadge labels={labels} state={state} />}
      />

      <section className="panel table-panel">
        <PanelTitle labels={labels} kickerKey="services.catalogKicker" titleKey="services.catalogTitle" meta={`${data.services.length} items`} />
        <div className="recent-table service-table" aria-label="Monitored services">
          <div className="table-row table-head">
            <span>{labels.node('common.service')}</span>
            <span>{labels.node('services.owner')}</span>
            <span>{labels.node('services.tier')}</span>
            <span>{labels.node('services.autoRemediate')}</span>
            <span>{labels.node('services.dependsOn')}</span>
            <span>{labels.node('services.links')}</span>
          </div>
          {data.services.map((service) => (
            <div className="table-row" key={service.service}>
              <span>
                <strong>{service.display_name ?? service.service}</strong>
                <small className="mono">{service.service}</small>
              </span>
              <span>
                {service.owner_team ? (
                  <>
                    <strong>{service.owner_team}</strong>
                    {service.owner_email ? <small>{service.owner_email}</small> : null}
                  </>
                ) : (
                  <small>{labels.node('services.noOwner')}</small>
                )}
              </span>
              <span>{service.tier ?? labels.node('common.unknown')}</span>
              <span>{service.auto_remediate === null ? labels.node('common.unknown') : labels.node(service.auto_remediate ? 'common.yes' : 'common.no')}</span>
              <span>
                {service.depends_on && service.depends_on.length > 0 ? (
                  <div className="dep-chip-list">
                    {service.depends_on.map((dep) => <code className="dep-chip" key={dep}>{dep}</code>)}
                  </div>
                ) : (
                  <small>—</small>
                )}
              </span>
              <span className="service-links">
                {service.runbook_url ? (
                  <a href={service.runbook_url} target="_blank" rel="noreferrer">Runbook<ArrowUpRight size={12} /></a>
                ) : (
                  <small>{labels.node('services.noRunbook')}</small>
                )}
                {service.log_url ? <a href={service.log_url} target="_blank" rel="noreferrer">Logs<ArrowUpRight size={12} /></a> : null}
              </span>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
