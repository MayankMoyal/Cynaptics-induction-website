/** API timestamps are Unix seconds. One format everywhere, in the viewer's local time. */
const dtf = new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short' })
const tf = new Intl.DateTimeFormat('en-IN', { hour: 'numeric', minute: '2-digit' })

export const fmtDateTime = (s: number | null | undefined) => (s ? dtf.format(new Date(s * 1000)) : '—')
export const fmtTime = (s: number) => tf.format(new Date(s * 1000))
export const nowS = () => Math.floor(Date.now() / 1000)

/** Time left until a Unix time: hours on the last day, days before that. The CLI words it the same way. */
export function fmtUntil(s: number) {
  const hours = Math.max(1, Math.round((s - nowS()) / 3600))
  const [n, unit] = hours < 24 ? [hours, 'hour'] : [Math.round(hours / 24), 'day']
  return `${n} ${unit}${n === 1 ? '' : 's'}`
}

/** datetime-local value <-> Unix seconds (local time). */
export function toLocalInput(s: number | null | undefined) {
  if (!s) return ''
  const d = new Date(s * 1000)
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`
}
export const fromLocalInput = (v: string) => (v ? Math.floor(new Date(v).getTime() / 1000) : null)
