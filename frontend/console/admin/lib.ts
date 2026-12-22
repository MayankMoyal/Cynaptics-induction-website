import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError, download } from '../api'
import { roleLabel } from '../auth/AuthProvider'
import { fmtDateTime } from '../lib/format'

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

const LABELS: Record<string, string> = {
  id: 'ID', uid: 'User ID', user_id: 'User ID', submission_id: 'Submission', submission_uuid: 'UUID', code_uuid: 'Code UUID', weights_uuid: 'Weights UUID', tensor_uuid: 'Tensor UUID',
  display_name: 'Leaderboard name', error_code: 'Error', public_f1: 'Public macro F1', private_f1: 'Private macro F1', locked_by: 'Worker', assignee: 'Assigned to', actor_email: 'Actor',
  publish_at: 'Publishes', expire_at: 'Expires', updated_by: 'Updated by', created_by: 'Created by', added_by: 'Added by', last_seen_at: 'Last seen', ip: 'IP address',
  zip_sha256: 'ZIP SHA-256', dataset_sha256: 'Labels SHA-256', dataset_ids: 'Image IDs SHA-256', size_bytes: 'Size (bytes)', body_md: 'Body', message_md: 'Message',
}
/** Column and field names in words: created_at is "Created", mentor_email is "Mentor email". */
export function columnLabel(key: string) {
  if (LABELS[key]) return LABELS[key]
  const text = key.replace(/_(at|json)$/, '').replace(/_/g, ' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}

const AUDIENCE: Record<string, string> = { all: 'All students', users: 'Chosen students', shortlisted: 'Shortlisted students' }
const YES_NO = /^(held|refunded|invalidated|counted|hidden|pinned|baseline|private|is_earliest|added_manually)$/
const SCORE = /(^|_)(score|f1)$/
const TIME = /_at$|_until$|_after$|^last_/

/** Turn any cell value into short display text. The key picks the format, so a value reads the same on every page. */
export function cell(v: unknown, key = ''): string {
  if (v === null || v === undefined || v === '') return '—'
  if (typeof v === 'boolean' || (YES_NO.test(key) && (v === 0 || v === 1))) return v ? 'Yes' : 'No'
  if (key === 'role') return roleLabel(v)
  if (key === 'audience') return AUDIENCE[String(v)] ?? String(v)
  // SQLite text timestamps are UTC.
  if (typeof v === 'string' && /^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$/.test(v)) return fmtDateTime(Date.parse(v.replace(' ', 'T') + 'Z') / 1000)
  if (TIME.test(key) && /^\d+$/.test(String(v))) return fmtDateTime(Number(v))
  if (typeof v === 'number') {
    if (SCORE.test(key)) return `${(v * 100).toFixed(2)}%`
    return String(Number.isInteger(v) ? v : v.toFixed(4))
  }
  if (typeof v === 'object') return JSON.stringify(v)
  return String(v)
}

export const SEVERITY_ORDER: Record<string, number> = { HIGH: 0, MEDIUM: 1, LOW: 2 }
