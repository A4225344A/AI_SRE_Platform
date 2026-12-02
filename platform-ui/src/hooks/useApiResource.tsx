import { getJson } from '../api/client'
import type { AsyncState } from '../types'
import { useQuery } from '@tanstack/react-query'

export function useApiResource<T>(url: string, fallbackData: T, sourceKey: string): AsyncState<T> {
  const query = useQuery<T, Error>({
    queryKey: [url],
    queryFn: () => getJson<T>(url),
    staleTime: 15_000,
  })

  // Keep cached data visible while a background refresh runs.
  if (query.data !== undefined) return { status: 'ready', data: query.data, error: null, fallback: false, source: sourceKey }
  if (query.isError) return { status: 'error', data: fallbackData, error: `${url}: ${query.error.message}`, fallback: true, source: sourceKey }
  return { status: 'loading', data: fallbackData, error: null, fallback: false, source: sourceKey }
}
