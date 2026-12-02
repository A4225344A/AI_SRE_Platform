import { useEffect } from 'react'
import { useState } from 'react'

export function useApiHealth(): boolean | null {
  const [healthy, setHealthy] = useState<boolean | null>(null)

  useEffect(() => {
    let active = true
    const check = () => {
      fetch('/readyz')
        .then((response) => {
          if (active) setHealthy(response.ok)
        })
        .catch(() => {
          if (active) setHealthy(false)
        })
    }
    check()
    const interval = window.setInterval(check, 30000)
    return () => {
      active = false
      window.clearInterval(interval)
    }
  }, [])

  return healthy
}
