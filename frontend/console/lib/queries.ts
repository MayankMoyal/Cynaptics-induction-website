import { useQuery } from '@tanstack/react-query'
import { api, ApiError } from '../api'
import { usePollInterval } from './activity'
import type { Competition } from './types'

/** Client errors need the user to act, so they are not retried. */
const retry = (count: number, e: unknown) => {
  if (e instanceof ApiError && e.status >= 400 && e.status < 500 && e.status !== 429) return false
  return count < 2
}

export function useCompetition() {
  const interval = usePollInterval()
  return useQuery<Competition, ApiError>({ queryKey: ['competition'], queryFn: () => api.get('/competition'), refetchInterval: interval, retry })
}
