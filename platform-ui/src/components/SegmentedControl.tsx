import type { ReactNode } from 'react'

export function SegmentedControl({ ariaLabel, icon, value, options, onChange }: { ariaLabel: string; icon: ReactNode; value: string; options: { value: string; label: string }[]; onChange: (value: string) => void }) {
  return (
    <div className="segmented" aria-label={ariaLabel}>
      <span>{icon}</span>
      {options.map((option) => (
        <button className={option.value === value ? 'selected' : ''} type="button" key={option.value} onClick={() => onChange(option.value)}>{option.label}</button>
      ))}
    </div>
  )
}
