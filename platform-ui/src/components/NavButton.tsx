import { LayoutDashboard } from 'lucide-react'
import type { ReactNode } from 'react'

export function NavButton({ active, icon: Icon, label, onClick }: { active: boolean; icon: typeof LayoutDashboard; label: ReactNode; onClick: () => void }) {
  return <button className={`nav-button ${active ? 'active' : ''}`} type="button" onClick={onClick}><Icon size={17} /><span>{label}</span></button>
}
