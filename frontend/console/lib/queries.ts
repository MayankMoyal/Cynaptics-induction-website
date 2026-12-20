import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError } from '../api'
import { usePollInterval } from './activity'
import type {
  ActiveJob, Announcement, BoardRow, Competition, MyRank, Notification, Quota, ResultList,
  SubmissionDetail, SubmissionLogs, SubmissionRow,
} from './types'

/** Errors that should not be retried by react-query (the user must act). */
const retry = (count: number, e: unknown) => {
  if (e instanceof ApiError && e.status >= 400 && e.status < 500 && e.status !== 429) return false
  return count < 2
}

export const qk = {
  competition: ['competition'] as const,
  quota: ['quota'] as const,
  status: ['me', 'status'] as const,
  myRank: ['leaderboard', 'me'] as const,
  board: ['leaderboard'] as const,
  announcements: ['announcements'] as const,
  notifications: ['notifications'] as const,
  results: ['results'] as const,
  submissions: ['submissions'] as const,
  submission: (id: string | number) => ['submissions', String(id)] as const,
  logs: (id: string | number) => ['submissions', String(id), 'logs'] as const,
}

function useLive<T>(key: readonly unknown[], path: string, poll = true) {
  const interval = usePollInterval(poll)
  return useQuery<T, ApiError>({ queryKey: key, queryFn: () => api.get<T>(path), refetchInterval: interval, retry })
}

export const useCompetition = () => useLive<Competition>(qk.competition, '/competition')
export const useQuota = () => useLive<Quota>(qk.quota, '/quota')
export const useActiveJob = () => useLive<ActiveJob | null>(qk.status, '/me/status')
export const useMyRank = () => useLive<MyRank | null>(qk.myRank, '/leaderboard/me')
export const useNotifications = () => useLive<Notification[]>(qk.notifications, '/notifications')
export const useResults = () => useLive<ResultList[]>(qk.results, '/results')
export const useSubmissions = () => useLive<SubmissionRow[]>(qk.submissions, '/submissions')

/** Report and evidence pages don't poll. */
export const useSubmission = (id: string) =>
  useQuery<SubmissionDetail, ApiError>({ queryKey: qk.submission(id), queryFn: () => api.get(`/submissions/${id}`), retry })
export const useSubmissionLogs = (id: string, enabled: boolean) =>
  useQuery<SubmissionLogs, ApiError>({ queryKey: qk.logs(id), queryFn: () => api.get(`/submissions/${id}/logs`), enabled, retry })

/* ---------- announcements: incremental with ?since ---------- */
let lastSince = 0
let annStore: Announcement[] = []
async function fetchAnnouncements(): Promise<Announcement[]> {
  const fresh = await api.get<Announcement[]>(lastSince ? `/announcements?since=${lastSince}` : '/announcements')
  const byId = new Map(annStore.map((a) => [a.id, a]))
  for (const a of fresh || []) byId.set(a.id, a)
  annStore = [...byId.values()].sort((a, b) => Number(b.pinned) - Number(a.pinned) || b.publish_at - a.publish_at)
  for (const a of annStore) lastSince = Math.max(lastSince, a.publish_at)
  return annStore
}
export function useAnnouncements() {
  const interval = usePollInterval()
  return useQuery<Announcement[], ApiError>({ queryKey: qk.announcements, queryFn: fetchAnnouncements, refetchInterval: interval, retry })
}

export function useMarkRead(kind: 'announcements' | 'notifications') {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api.post(`/${kind}/${id}/read`),
    onMutate: (id: number) => {
      const key = kind === 'announcements' ? qk.announcements : qk.notifications
      const now = Math.floor(Date.now() / 1000)
      qc.setQueryData<{ id: number; read_at: number | null }[]>(key, (old) =>
        old?.map((x) => (x.id === id ? { ...x, read_at: x.read_at ?? now } : x)))
      if (kind === 'announcements') annStore = annStore.map((a) => (a.id === id ? { ...a, read_at: a.read_at ?? now } : a))
    },
  })
}

/* ---------- leaderboard with static fallback + localStorage ---------- */
const LS_BOARD = 'cyn.board'
const LS_PREV = 'cyn.previousBoard'
export interface BoardState {
  rows: BoardRow[]
  previous: BoardRow[]
  live: boolean
  fetchedAt: number
}

function readLS<T>(k: string, d: T): T {
  try { const v = localStorage.getItem(k); return v ? (JSON.parse(v) as T) : d } catch { return d }
}
const sameBoard = (a: BoardRow[], b: BoardRow[]) =>
  a.length === b.length && a.every((r, i) => r.display_name === b[i].display_name && r.rank === b[i].rank && r.score === b[i].score)

export function boardUrl() {
  return import.meta.env.VITE_BOARD_URL || `${import.meta.env.BASE_URL}leaderboard.json`
}

async function fetchBoard(): Promise<BoardState> {
  const saved = readLS<{ rows: BoardRow[]; fetchedAt: number } | null>(LS_BOARD, null)
  let rows: BoardRow[]
  let live = true
  try {
    rows = await api.get<BoardRow[]>('/leaderboard')
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) throw e
    live = false
    try {
      const r = await fetch(boardUrl(), { cache: 'no-cache' })
      if (!r.ok) throw new Error('board fallback failed')
      rows = await r.json()
    } catch {
      if (saved) return { rows: saved.rows, previous: readLS(LS_PREV, []), live: false, fetchedAt: saved.fetchedAt }
      throw new ApiError(0, 'NETWORK', 'The leaderboard is unreachable right now.')
    }
  }
  let previous = readLS<BoardRow[]>(LS_PREV, [])
  if (saved && !sameBoard(saved.rows, rows)) {
    previous = saved.rows
    localStorage.setItem(LS_PREV, JSON.stringify(previous))
  }
  const fetchedAt = Math.floor(Date.now() / 1000)
  localStorage.setItem(LS_BOARD, JSON.stringify({ rows, fetchedAt }))
  return { rows, previous, live, fetchedAt }
}

export function useBoard() {
  const interval = usePollInterval()
  return useQuery<BoardState, ApiError>({
    queryKey: qk.board,
    queryFn: fetchBoard,
    refetchInterval: interval,
    retry: false,
    // Shows the last board instantly on revisit.
    placeholderData: (prev) => prev ?? (() => {
      const saved = readLS<{ rows: BoardRow[]; fetchedAt: number } | null>(LS_BOARD, null)
      return saved ? { rows: saved.rows, previous: readLS(LS_PREV, []), live: true, fetchedAt: saved.fetchedAt } : undefined
    })(),
  })
}
