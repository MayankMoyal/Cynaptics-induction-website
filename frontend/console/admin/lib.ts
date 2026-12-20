import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError, download } from '../api'

export type Row = Record<string, unknown>
export interface Page { rows: Row[]; total: number | null }
export const PAGE_SIZE = 200

export const SECTIONS = ['users', 'submissions', 'queue', 'cases', 'audit', 'announcements', 'shortlists', 'settings', 'notes', 'actions', 'members', 'evaluations', 'entries', 'system', 'adjustments', 'mentors'] as const
export type Section = (typeof SECTIONS)[number]

function normalise(d: unknown): Page {
  if (Array.isArray(d)) return { rows: d as Row[], total: null }
  const o = (d ?? {}) as { rows?: Row[]; items?: Row[]; data?: Row[]; total?: number }
  return { rows: o.rows ?? o.items ?? o.data ?? [], total: typeof o.total === 'number' ? o.total : null }
}

export function dataPath(section: string, q = '', offset = 0, exp = false) {
  const p = new URLSearchParams()
  if (q) p.set('q', q)
  if (offset) p.set('offset', String(offset))
  if (exp) p.set('export', 'true')
  const s = p.toString()
  return `/admin/data/${section}${s ? `?${s}` : ''}`
}

export function useAdminData(section: string, q = '', offset = 0, enabled = true) {
  return useQuery<Page, ApiError>({
    queryKey: ['admin', 'data', section, q, offset],
    queryFn: async () => {
      const page=normalise(await api.get(dataPath(section,q,offset)))
      for(const row of page.rows){
        if(section==='members'){row.uid=row.user_id;row.similarity=row.similarity_json}
        if(section==='cases')row.assignee=row.assigned_to
        if(section==='submissions')row.uid=row.user_id
        if(section==='audit'){
          row.actor=row.actor_email;row.target=row.target_type+' '+row.target_id
          row.before=row.before_json;row.after=row.after_json
        }
        if(section==='announcements'&&typeof row.audience_user_ids==='string'){
          row.audience_user_ids=JSON.parse(row.audience_user_ids||'[]')
        }
      }
      return page
    },
    enabled,
    refetchInterval: ['submissions','queue','system','cases'].includes(section)?10000:30000,
    refetchIntervalInBackground:false,
    retry: false,
    placeholderData: (p) => p,
  })
}

export const exportCsv = (section: string, q: string) => download(dataPath(section, q, 0, true), `${section}.csv`)

export interface ActionBody { reason: string; confirmation: string; value?: string | number; case?: string | number }
export const postAction = (section: string, target: string | number, action: string, body: ActionBody) =>
  api.post<unknown>(`/admin/action/${section}/${encodeURIComponent(String(target))}/${action}`, {...body,value:String(body.value??"")})

export function useInvalidateAdmin() {
  const qc = useQueryClient()
  return () => Promise.all([qc.invalidateQueries({queryKey:['admin']}),qc.invalidateQueries({queryKey:['competition']})])
}

/** Turn any cell value into short display text. */
export function cell(v: unknown): string {
  if (v === null || v === undefined) return '—'
  if (typeof v === 'boolean') return v ? 'yes' : 'no'
  if (typeof v === 'number') {
    // Unix seconds between 2001 and 2100 look like timestamps.
    if (Number.isInteger(v) && v > 1e9 && v < 4.1e9) return new Date(v * 1000).toLocaleString()
    return String(Number.isInteger(v) ? v : v.toFixed(4))
  }
  if (typeof v === 'object') return JSON.stringify(v)
  return String(v)
}

export const SEVERITY_ORDER: Record<string, number> = { HIGH: 0, MEDIUM: 1, LOW: 2 }
