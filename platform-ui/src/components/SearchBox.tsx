import type { Labeler } from '../types'
import type { SearchResults } from '../types'
import { AlertTriangle } from 'lucide-react'
import { Search } from 'lucide-react'
import { Server } from 'lucide-react'
import { useEffect } from 'react'
import { useState } from 'react'

export function SearchBox({ labels, navigate }: { labels: Labeler; navigate: (href: string) => void }) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<SearchResults | null>(null)
  const [open, setOpen] = useState(false)

  useEffect(() => {
    const term = query.trim()
    if (term.length < 2) return
    let active = true
    const timer = window.setTimeout(() => {
      fetch(`/api/v1/search?q=${encodeURIComponent(term)}`)
        .then((response) => (response.ok ? (response.json() as Promise<SearchResults>) : Promise.reject(new Error(`HTTP ${response.status}`))))
        .then((data) => {
          if (active) setResults(data)
        })
        .catch(() => {
          if (active) setResults(null)
        })
    }, 250)
    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [query])

  const trimmed = query.trim()
  const showPanel = open && trimmed.length >= 2
  const hasResults = results !== null && (results.services.length > 0 || results.incidents.length > 0)

  return (
    <div className="search-box" onBlur={() => window.setTimeout(() => setOpen(false), 150)}>
      <Search size={16} />
      <input
        type="text"
        value={query}
        placeholder={labels.text('chrome.search')}
        onChange={(event) => {
          setQuery(event.target.value)
          setOpen(true)
        }}
        onFocus={() => setOpen(true)}
      />
      {showPanel && (
        <div className="search-results">
          {!hasResults && <div className="search-empty">{labels.node('chrome.searchEmpty')}</div>}
          {results?.incidents.map((incident) => (
            <button
              className="search-result-row"
              type="button"
              key={`incident-${incident.id}`}
              onMouseDown={() => {
                navigate(`/incidents/${incident.id}`)
                setQuery('')
                setOpen(false)
              }}
            >
              <AlertTriangle size={14} />
              <span>#{incident.id} {incident.service} — {incident.alertname ?? incident.status}</span>
            </button>
          ))}
          {results?.services.map((service) => (
            <div className="search-result-row search-result-static" key={`service-${service.service}`}>
              <Server size={14} />
              <span>{service.display_name ?? service.service}{service.owner_team ? ` — ${service.owner_team}` : ''}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
