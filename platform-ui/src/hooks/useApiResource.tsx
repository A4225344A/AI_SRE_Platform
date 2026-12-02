import type { AsyncState } from '../types'
import { useQuery } from '@tanstack/react-query'

export function useApiResource<T>(url: string, fallbackData: T, sourceKey: string): AsyncState<T> {
  const query = useQuery<T, Error>({
    queryKey: [url],
    queryFn: async () => {
      const response = await fetch(url)
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
      return (await response.json()) as T
    },
    staleTime: 15_000,
  })

  // query.data survives across mounts (cached by queryKey), so switching tabs and
  // back shows the last known-good payload immediately instead of replaying the
  // fallback-sample -> real-data swap that used to cause the visible flicker.
  if (query.data !== undefined) return { status: 'ready', data: query.data, error: null, fallback: false, source: sourceKey }
  if (query.isError) return { status: 'error', data: fallbackData, error: `${url}: ${query.error.message}`, fallback: true, source: sourceKey }
  return { status: 'loading', data: fallbackData, error: null, fallback: false, source: sourceKey }
}
