import type { ThemeMode } from '../types'
import MuiToggleButton from '@mui/material/ToggleButton'
import MuiToggleButtonGroup from '@mui/material/ToggleButtonGroup'
import { Moon } from 'lucide-react'
import { Sun } from 'lucide-react'
import type { MouseEvent } from 'react'

export function MuiThemeToggle({ value, onChange }: { value: ThemeMode; onChange: (value: ThemeMode) => void }) {
  const handleChange = (_event: MouseEvent<HTMLElement>, nextMode: ThemeMode | null) => {
    if (nextMode !== null) onChange(nextMode)
  }

  return (
    <MuiToggleButtonGroup
      exclusive
      size="small"
      value={value}
      aria-label="Theme mode"
      onChange={handleChange}
      sx={{
        height: 38,
        borderRadius: '9px',
        border: '1px solid var(--color-line)',
        backgroundColor: 'var(--color-surface)',
        padding: '3px',
        '& .MuiToggleButtonGroup-grouped': {
          minWidth: 32,
          border: 0,
          borderRadius: '7px !important',
          color: 'var(--color-ink-faint)',
          padding: '5px 7px',
          '&.Mui-selected': {
            color: 'var(--color-ink)',
            backgroundColor: 'var(--color-accent-soft)',
          },
          '&.Mui-selected:hover': {
            backgroundColor: 'var(--color-accent-soft)',
          },
        },
      }}
    >
      <MuiToggleButton value="light" aria-label="Light mode">
        <Sun size={15} />
      </MuiToggleButton>
      <MuiToggleButton value="dark" aria-label="Dark mode">
        <Moon size={15} />
      </MuiToggleButton>
    </MuiToggleButtonGroup>
  )
}
