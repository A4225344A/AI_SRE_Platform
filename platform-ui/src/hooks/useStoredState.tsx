import { useCallback } from 'react'
import { useState } from 'react'

export function useStoredState<T extends string>(key: string, fallback: T): [T, (value: T) => void] {
  const [value, setValue] = useState<T>(() => {
    try {
      return (localStorage.getItem(key) as T | null) ?? fallback
    } catch {
      return fallback
    }
  })

  const update = useCallback(
    (next: T) => {
      setValue(next)
      try {
        localStorage.setItem(key, next)
      } catch {
        // Ignore storage errors in private browsing or locked-down consoles.
      }
    },
    [key],
  )

  return [value, update]
}
