/** All API timestamps are Unix seconds; shown in the user's local time (IST for most users). */
const dtf = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const tf = new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit' })
const df = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' })

export const fmtDateTime = (s: number | null | undefined) => (s ? dtf.format(new Date(s * 1000)) : '—')
export const fmtTime = (s: number) => tf.format(new Date(s * 1000))
export const fmtDay = (s: number) => df.format(new Date(s * 1000))
export const nowS = () => Math.floor(Date.now() / 1000)

export function fmtDuration(totalS: number): string {
  const s = Math.max(0, Math.round(totalS))
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60
  if (d) return `${d}d ${h}h ${m}m`
  if (h) return `${h}h ${m}m`
  if (m) return `${m}m ${sec}s`
  return `${sec}s`
}

export function fmtAgo(s: number): string {
  const diff = nowS() - s
  if (diff < 5) return 'just now'
  if (diff < 60) return `${diff}s ago`
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`
  return fmtDay(s)
}

export const fmtScore = (n: number | null | undefined, digits = 4) =>
  n === null || n === undefined || Number.isNaN(n) ? '—' : n.toFixed(digits)

export const pct = (n: number) => `${(n * 100).toFixed(1)}%`

export function fmtBytes(b: number) {
  if (b < 1024) return `${b} B`
  if (b < 1024 ** 2) return `${(b / 1024).toFixed(1)} KB`
  if (b < 1024 ** 3) return `${(b / 1024 ** 2).toFixed(1)} MB`
  return `${(b / 1024 ** 3).toFixed(2)} GB`
}

export const shortUuid = (u: string) => (u.length > 13 ? `${u.slice(0, 8)}…${u.slice(-4)}` : u)

/** datetime-local value <-> Unix seconds (local time). */
export function toLocalInput(s: number | null | undefined) {
  if (!s) return ''
  const d = new Date(s * 1000)
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`
}
export const fromLocalInput = (v: string) => (v ? Math.floor(new Date(v).getTime() / 1000) : null)
