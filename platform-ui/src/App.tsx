import { sampleScorecardLatest } from './api/demo'
import { MuiThemeToggle } from './components/MuiThemeToggle'
import { NavButton } from './components/NavButton'
import { SearchBox } from './components/SearchBox'
import { SegmentedControl } from './components/SegmentedControl'
import { useApiHealth } from './hooks/useApiHealth'
import { useApiResource } from './hooks/useApiResource'
import { useLabels } from './hooks/useLabels'
import { useStoredState } from './hooks/useStoredState'
import { operatorInitials } from './lib/format'
import { routeFromPath } from './lib/format'
import { ApprovalsPage } from './pages/ApprovalsPage'
import { AuditLogPage } from './pages/AuditLogPage'
import { IncidentPage } from './pages/IncidentPage'
import { OverviewPage } from './pages/OverviewPage'
import { ServiceCatalogPage } from './pages/ServiceCatalogPage'
import { SettingsPage } from './pages/SettingsPage'
import type { LanguageMode } from './types'
import type { RouteState } from './types'
import type { ThemeMode } from './types'
import CssBaseline from '@mui/material/CssBaseline'
import { createTheme } from '@mui/material/styles'
import { ThemeProvider } from '@mui/material/styles'
import { AlertTriangle } from 'lucide-react'
import { GitPullRequest } from 'lucide-react'
import { Languages } from 'lucide-react'
import { LayoutDashboard } from 'lucide-react'
import { Menu } from 'lucide-react'
import { RefreshCw } from 'lucide-react'
import { ScrollText } from 'lucide-react'
import { Server } from 'lucide-react'
import { Settings2 } from 'lucide-react'
import { Sparkles } from 'lucide-react'
import { useCallback } from 'react'
import { useEffect } from 'react'
import { useMemo } from 'react'
import { useState } from 'react'
import './App.css'

function App() {
  const [route, setRoute] = useState<RouteState>(() => routeFromPath(window.location.pathname))
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [theme, setTheme] = useStoredState<ThemeMode>('engops-theme', 'light')
  const [language, setLanguage] = useStoredState<LanguageMode>('engops-language-mode', 'zh')
  const [operatorName, setOperatorName] = useStoredState<string>('engops-operator-name', 'lab-ui')
  const [windowHours, setWindowHours] = useState(24)
  const apiHealthy = useApiHealth()
  const sidebarScorecard = useApiResource('/api/v1/scorecards/selfheal-readiness/latest', sampleScorecardLatest, 'sources.scorecard')
  const labels = useLabels(language)
  const muiTheme = useMemo(
    () =>
      createTheme({
        palette: {
          mode: theme,
          primary: { main: theme === 'dark' ? '#86a3ff' : '#335cff' },
          background: {
            default: theme === 'dark' ? '#0d111a' : '#eef2f7',
            paper: theme === 'dark' ? '#121826' : '#ffffff',
          },
        },
        shape: { borderRadius: 8 },
        typography: {
          fontFamily: "Inter, 'Source Han Sans TC', 'Noto Sans TC', system-ui, sans-serif",
          button: { textTransform: 'none', fontWeight: 700 },
        },
      }),
    [theme],
  )

  useEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])

  useEffect(() => {
    labels.changeLanguage(language)
  }, [labels, language])

  useEffect(() => {
    const syncRoute = () => setRoute(routeFromPath(window.location.pathname))
    window.addEventListener('popstate', syncRoute)
    return () => window.removeEventListener('popstate', syncRoute)
  }, [])

  const navigate = useCallback((href: string) => {
    window.history.pushState({}, '', href)
    setRoute(routeFromPath(href))
    setMobileNavOpen(false)
  }, [])

  return (
    <ThemeProvider theme={muiTheme}>
      <CssBaseline />
      <div className="app-shell">
      <aside className={`sidebar ${mobileNavOpen ? 'open' : ''}`}>
        <div className="brand">
          <div className="brand-mark">
            <Sparkles size={18} />
          </div>
          <div>
            <strong>EngOps</strong>
            <span>Control Plane</span>
          </div>
        </div>

        <nav className="nav-list" aria-label="Primary navigation">
          <NavButton active={route.name === 'overview'} icon={LayoutDashboard} label={labels.node('nav.operations')} onClick={() => navigate('/')} />
          <NavButton active={route.name === 'incident'} icon={AlertTriangle} label={labels.node('nav.incidents')} onClick={() => navigate('/incidents/922')} />
          <NavButton active={route.name === 'services'} icon={Server} label={labels.node('nav.services')} onClick={() => navigate('/services')} />
          <NavButton active={route.name === 'approvals'} icon={GitPullRequest} label={labels.node('nav.reviews')} onClick={() => navigate('/approvals')} />
          <NavButton active={route.name === 'audit'} icon={ScrollText} label={labels.node('nav.audit')} onClick={() => navigate('/audit-log')} />
          <NavButton active={route.name === 'settings'} icon={Settings2} label={labels.node('nav.controls')} onClick={() => navigate('/settings/log-sink')} />
        </nav>

        <div className="sidebar-card">
          <span className="section-kicker">{labels.node('chrome.scorecard')}</span>
          <strong>{sidebarScorecard.data.totals.percent === null ? 'N/A' : `${sidebarScorecard.data.totals.percent}%`}</strong>
          <small>{labels.node('chrome.productionReadiness')}</small>
          <div className="mini-meter"><span style={{ width: `${sidebarScorecard.data.totals.percent ?? 0}%` }} /></div>
        </div>

        <div className="sidebar-footer">
          <div className="health-chip" title={apiHealthy === false ? labels.text('chrome.dependenciesUnavailable') : undefined}>
            <span className={`live-dot${apiHealthy === false ? ' down' : apiHealthy === null ? ' pending' : ''}`} />
            <span>API</span>
            <code>/readyz</code>
          </div>
          <button
            className="operator"
            type="button"
            title={labels.text('chrome.operatorEdit')}
            onClick={() => {
              const next = window.prompt(labels.text('chrome.operatorEdit'), operatorName)
              if (next && next.trim()) setOperatorName(next.trim())
            }}
          >
            <span className="avatar">{operatorInitials(operatorName)}</span>
            <div>
              <strong>{operatorName}</strong>
              <small>{labels.node('chrome.operatorRole')}</small>
            </div>
          </button>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <button className="icon-button mobile-only" type="button" aria-label="Open navigation" onClick={() => setMobileNavOpen((open) => !open)}>
            <Menu size={20} />
          </button>
          <SearchBox labels={labels} navigate={navigate} />
          <div className="top-actions">
            <SegmentedControl
              ariaLabel="Language"
              icon={<Languages size={15} />}
              value={language}
              options={[
                { value: 'en', label: 'EN' },
                { value: 'zh', label: '中' },
                { value: 'both', label: 'Both' },
              ]}
              onChange={(next) => setLanguage(next as LanguageMode)}
            />
            <MuiThemeToggle value={theme} onChange={setTheme} />
            <button className="icon-button" type="button" aria-label="Refresh" onClick={() => window.location.reload()}>
              <RefreshCw size={17} />
            </button>
          </div>
        </header>

        {route.name === 'overview' && <OverviewPage labels={labels} navigate={navigate} operatorName={operatorName} windowHours={windowHours} setWindowHours={setWindowHours} />}
        {route.name === 'incident' && <IncidentPage labels={labels} incidentId={route.id} />}
        {route.name === 'services' && <ServiceCatalogPage labels={labels} />}
        {route.name === 'approvals' && <ApprovalsPage labels={labels} />}
        {route.name === 'audit' && <AuditLogPage labels={labels} />}
        {route.name === 'settings' && <SettingsPage labels={labels} />}
      </main>
      </div>
    </ThemeProvider>
  )
}

export default App
