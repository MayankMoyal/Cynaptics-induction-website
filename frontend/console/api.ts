import {adminToken,base} from '../account'

export const API_BASE = `${base}/api/v1`

export interface FieldError { field: string; message: string }

/** Every API failure is turned into this. `message` is always safe to show the user. */
export class ApiError extends Error {
  status: number
  code: string
  details: unknown
  retryAfter: number | null
  constructor(status: number, code: string, message: string, details?: unknown, retryAfter: number | null = null) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
    this.retryAfter = retryAfter
  }
  get fieldErrors(): FieldError[] {
    return Array.isArray(this.details)
      ? (this.details as FieldError[]).filter((d) => d && typeof d.field === 'string')
      : []
  }
  is(status: number, text?: string) {
    return this.status === status && (!text || this.message.toLowerCase().includes(text.toLowerCase()))
  }
}

export function parseRetryAfter(v: string | null): number | null {
  if (!v) return null
  const n = Number(v)
  if (Number.isFinite(n)) return Math.max(0, Math.round(n))
  const t = Date.parse(v)
  return Number.isFinite(t) ? Math.max(0, Math.round((t - Date.now()) / 1000)) : null
}

type UnauthorizedHandler = () => void
let onUnauthorized: UnauthorizedHandler = () => {}
export function setUnauthorizedHandler(fn: UnauthorizedHandler) { onUnauthorized = fn }
export function clearSessionCache(){etagCache.clear()}

const etagCache = new Map<string, { etag: string; data: unknown }>()
/** Paths that use If-None-Match. Matched on the path without its query string. */
const ETAG_PATHS = ['/leaderboard', '/me/status', '/announcements']

export interface RequestOptions {
  method?: string
  body?: unknown
  /** Raw body (e.g. a Blob chunk). No JSON content type is set. */
  raw?: BodyInit
  signal?: AbortSignal
  headers?: Record<string, string>
  /** Return the Response instead of parsing JSON. */
  asResponse?: boolean
}

async function authHeader(): Promise<Record<string, string>> {
  const token = await adminToken()
  return token ? { Authorization: `Bearer ${token}` } : {}
}

export async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const method = (opts.method || 'GET').toUpperCase()
  const headers: Record<string, string> = { ...(await authHeader()), ...(opts.headers || {}) }
  const bare = path.split('?')[0]
  const useEtag = method === 'GET' && ETAG_PATHS.includes(bare)
  const cached = useEtag ? etagCache.get(path) : undefined
  if (cached) headers['If-None-Match'] = cached.etag
  let body: BodyInit | undefined
  if (opts.raw !== undefined) body = opts.raw
  else if (opts.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(opts.body)
  }

  let res: Response
  try {
    res = await fetch(API_BASE + path, { method, headers, body, signal: opts.signal })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError(0, 'NETWORK', "Can't reach the server. Check your connection; we'll keep trying.")
  }

  if (res.status === 304 && cached) return cached.data as T
  if (!res.ok) throw await toApiError(res)
  if (opts.asResponse) return res as unknown as T
  if (res.status === 204) return null as T
  const text = await res.text()
  const data = text ? JSON.parse(text) : null
  if (useEtag) {
    const etag = res.headers.get('ETag')
    if (etag) etagCache.set(path, { etag, data })
  }
  return data as T
}

async function toApiError(res: Response): Promise<ApiError> {
  const retryAfter = parseRetryAfter(res.headers.get('Retry-After'))
  let code = 'HTTP_' + res.status
  let message = defaultMessage(res.status)
  let details: unknown
  try {
    const j = await res.json()
    if (j?.error) {
      code = j.error.code || code
      message = j.error.message || message
      details = j.error.details
    }
  } catch { /* non-JSON body: keep the friendly default */ }
  if (res.status === 401) onUnauthorized()
  return new ApiError(res.status, code, message, details, retryAfter)
}

function defaultMessage(status: number) {
  if (status === 401) return 'Please sign in again.'
  if (status === 403) return "You don't have access to this."
  if (status === 404) return 'Not found.'
  if (status === 429) return 'Too many requests. Please wait a moment.'
  if (status >= 500) return 'Busy right now. Please try again shortly.'
  return 'Something went wrong.'
}

export const api = {
  get: <T>(p: string, o?: RequestOptions) => request<T>(p, o),
  post: <T>(p: string, body?: unknown, o?: RequestOptions) => request<T>(p, { ...o, method: 'POST', body }),
  patch: <T>(p: string, body?: unknown) => request<T>(p, { method: 'PATCH', body }),
  put: <T>(p: string, body?: unknown, o?: RequestOptions) => request<T>(p, { ...o, method: 'PUT', body }),
  del: <T>(p: string, body?: unknown) => request<T>(p, { method: 'DELETE', body }),
}

/** Fetches an authenticated file (CSV export etc.) and saves it. */
export async function download(path: string, filename: string) {
  const res = await request<Response>(path, { asResponse: true })
  const blob = await res.blob()
  const cd = res.headers.get('Content-Disposition')
  const m = cd && /filename="?([^";]+)"?/i.exec(cd)
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = m?.[1] || filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return e.message
  return 'Something went wrong. Please try again.'
}
