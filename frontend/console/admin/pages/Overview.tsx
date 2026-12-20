import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, ArrowRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { m, animate, useInView } from 'framer-motion'
import { useEffect, useRef } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, ApiError } from '../../api'
import { ErrorPanel, Spinner } from '../../components/ui'
import { usePollInterval } from '../../lib/activity'
import { color, font } from '../../tokens'
import { AdminTitle } from '../AdminApp'
import { useMentorSummary } from './Mentors'
import { cell, SEVERITY_ORDER } from '../lib'

interface OverviewData {
  users: number; active: number; submissions: number; today: number; queued: number
  user_errors: number; platform_errors: number
  cases: { severity: string; total: number }[]
  hourly: { hour: number | string; total: number }[]
  distribution: { score: number; total: number }[]
  running: Record<string, unknown>[]
  system: Record<string, unknown>
  daily_capacity: number; estimated_queue_minutes: number; capacity_warning: boolean
}

const tick = { fill: color.navy500, fontSize: 11, fontFamily: font.mono }
const n = (v: number) => v.toLocaleString('en-IN')

export default function Overview() {
  const interval = usePollInterval()
  const mentors = useMentorSummary()
  const q = useQuery<OverviewData, ApiError>({ queryKey: ['admin', 'overview'], queryFn: () => api.get('/admin/overview'), refetchInterval: interval })
  if (q.isPending) return <Spinner />
  if (q.error) return <ErrorPanel error={q.error} onRetry={() => q.refetch()} />
  const d = q.data
  const wait = Math.round(d.estimated_queue_minutes)
  const stats: { label: string; value: number; note: string; to?: string; link?: string }[] = [
    { label: 'Students', value: d.users, note: `${n(d.active)} active` },
    
    { label: 'Submissions', value: d.submissions, note: `${n(d.today)} in the last 24 hours` },
    { label: 'In queue', value: d.queued, note: `About ${wait} min to drain`, to: '/admin/queue', link: 'View queue' },
    { label: 'Failed', value: d.user_errors + d.platform_errors, note: `${n(d.user_errors)} student code · ${n(d.platform_errors)} platform` },
  ]
  const cases = [...d.cases].sort((a, b) => (SEVERITY_ORDER[a.severity] ?? 9) - (SEVERITY_ORDER[b.severity] ?? 9))
  const hourly = d.hourly.map((h) => ({ ...h, label: typeof h.hour === 'number' && h.hour > 0 ? new Date(h.hour * (h.hour > 1e9 ? 1000 : 3600000)).toLocaleTimeString([], { hour: '2-digit' }) : String(h.hour) }))
  const peak = Math.max(1, ...d.distribution.map((b) => b.total))
  const scored = d.distribution.reduce((a, b) => a + b.total, 0)
  const top = d.distribution.reduce((a, b) => (b.total > a.total ? b : a), d.distribution[0] ?? { score: 0, total: 0 })
  const classes = Array.isArray(d.system?.classes) ? (d.system.classes as unknown[]).length : '?'
  return (
    <div className="space-y-4">
      <AdminTitle title="Overview" sub={`Metric ${String(d.system?.metric ?? '')} · ${classes} classes · private split ${d.system?.private_split ? 'enabled' : 'disabled'}`} />
      {d.capacity_warning && (
        <div role="alert" className="flex items-center gap-3 rounded-md border border-amber/60 bg-amber/15 px-4 py-3 text-sm font-medium text-navy-900" data-testid="capacity-warning">
          <AlertTriangle className="h-4 w-4" strokeWidth={1.5} aria-hidden /> Capacity warning: the queue is close to the daily GPU capacity ({d.daily_capacity}/day, ~{wait} min to drain).
        </div>
      )}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {stats.map((s, i) => (
          <m.div key={s.label} className="panel flex flex-col p-5" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease: [0.2, 0, 0, 1], delay: 0.05 + i * 0.06 }}>
            <div className="flex items-baseline justify-between gap-2 text-sm text-navy-500">{s.label}{s.to && <Link to={s.to} className="inline-flex items-center gap-1 text-sm font-medium">{s.link} <ArrowRight className="h-4 w-4" strokeWidth={1.5} aria-hidden /></Link>}</div>
            <div className="mt-3 text-[40px] font-medium leading-none tabular-nums text-navy-900"><Count value={s.value} /></div>
            <div className="mt-3 text-sm text-navy-500">{s.note}</div>
          </m.div>
        ))}
      </div>
      <Link to="/admin/mentors" className="panel flex flex-wrap items-center justify-between gap-3 p-5">
        <span className="panel-title">Mentors</span>
        <span className="text-sm text-navy-500">
          {mentors.data
            ? `${n(mentors.data.assigned)} assignments · ${n(mentors.data.waiting)} waiting for sign-in · ${n(mentors.data.without)} students without a mentor`
            : mentors.isError ? 'Mentor counts unavailable' : 'Loading mentor counts…'}
        </span>
        <span className="inline-flex items-center gap-1 text-sm font-medium">Manage mentors <ArrowRight className="h-4 w-4" aria-hidden /></span>
      </Link>
      <div className="grid gap-4 lg:grid-cols-3">
        <section className="panel p-5 lg:col-span-2">
          <div className="mb-5 flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="panel-title">Submissions per hour</h2>
            <span className="text-sm text-navy-500">Last 24 hours · current hour in sky</span>
          </div>
          <div className="h-64 overflow-clip">
            <ResponsiveContainer>
              <BarChart data={hourly} margin={{ top: 4, right: 0, left: -8, bottom: 0 }}>
                <CartesianGrid stroke={color.line} vertical={false} />
                <XAxis dataKey="label" tick={tick} stroke={color.line} tickLine={false} interval="preserveStartEnd" minTickGap={24} />
                <YAxis tick={tick} stroke="transparent" allowDecimals={false} width={32} />
                <Tooltip cursor={{ fill: color.paper }} contentStyle={{ borderRadius: 8, border: `1px solid ${color.line}`, fontFamily: font.sans, fontSize: 13 }} />
                <Bar dataKey="total" name="Submissions" radius={[4, 4, 0, 0]} isAnimationActive={false}>
                  {hourly.map((_, i) => <Cell key={i} fill={i === hourly.length - 1 ? color.sky700 : color.navy300} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
        <section className="panel p-5">
          <div className="mb-5 flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="panel-title">Score distribution</h2>
            <span className="text-sm text-navy-500">{scored} scored</span>
          </div>
          <ul className="space-y-3">
            {[...d.distribution].reverse().map((b) => (
              <li key={b.score} className="grid grid-cols-[56px_1fr_24px] items-center gap-3 text-sm">
                <span className="font-mono text-xs text-navy-500">{(b.score * 100).toFixed(0)}%</span>
                <span className="h-2 overflow-hidden rounded-full bg-paper"><m.span className="block h-full origin-left rounded-full" initial={{ scaleX: 0 }} animate={{ scaleX: b.total / peak }} transition={{ duration: 0.7, ease: [0.2, 0, 0, 1], delay: 0.3 }} style={{ background: b === top ? color.sky700 : color.navy300 }} /></span>
                <span className="text-right tabular-nums text-navy-900">{b.total}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <section className="panel p-5">
          <h2 className="mb-4 panel-title">Open integrity cases</h2>
          {cases.length === 0 ? <p className="text-sm text-navy-500">No open cases</p> : (
            <ul className="divide-y divide-line">{cases.map((c) => <li key={c.severity}><Link to={`/admin/cases?severity=${c.severity}`} className="flex h-11 items-center justify-between no-underline hover:no-underline"><Sev s={c.severity} /><span className="inline-flex items-center gap-2 text-sm tabular-nums text-navy-900">{c.total} <ArrowRight className="h-4 w-4 text-navy-500" strokeWidth={1.5} aria-hidden /></span></Link></li>)}</ul>
          )}
        </section>
        <section className="overflow-hidden rounded-lg border border-navy-700 bg-navy-900 text-white lg:col-span-2">
          <div className="flex h-9 items-center gap-2 border-b border-navy-700 bg-navy-800 px-4"><span className="h-2.5 w-2.5 rounded-full bg-coral" /><span className="h-2.5 w-2.5 rounded-full bg-amber" /><span className="h-2.5 w-2.5 rounded-full bg-lime" /><span className="ml-2 font-mono text-xs text-navy-300">gpu worker</span></div>
          <div className="p-5 font-mono text-sm">
            <p className="text-navy-300"><span className="text-sky-500">❯</span> cynaptics queue --running</p>
            {d.running.length === 0 ? <p className="mt-3 text-navy-300"># nothing running</p> : (
              <ul className="mt-3 space-y-1">{d.running.map((j, i) => <li key={String(j.id ?? i)} className="flex flex-wrap gap-x-6 border-t border-dashed border-navy-700 py-2 first:border-0"><span className="text-sky-500">submission #{cell(j.submission_id)}</span><span>{cell(j.status).toLowerCase()}</span>{j.started_at ? <span className="text-navy-300">{cell(j.started_at)}</span> : null}</li>)}</ul>
            )}
          </div>
        </section>
      </div>
    </div>
  )
}

export function Sev({ s }: { s: string }) {
  const bg = s === 'HIGH' ? 'bg-coral/15' : s === 'MEDIUM' ? 'bg-amber/25' : 'bg-paper'
  const dot = s === 'HIGH' ? 'bg-coral' : s === 'MEDIUM' ? 'bg-amber' : 'bg-navy-300'
  return <span className={`caps inline-flex items-center gap-2 rounded-[4px] px-2 py-1 text-navy-900 ${bg}`}><span className={`h-1.5 w-1.5 rounded-full ${dot}`} aria-hidden />{s.toLowerCase()}</span>
}

function Count({ value }: { value: number }) {
  const ref = useRef<HTMLSpanElement>(null)
  const current = useRef(0)
  const seen = useInView(ref, { once: true })
  useEffect(() => {
    if (!seen || !ref.current) return
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) { current.current = value; ref.current.textContent = n(value); return }
    const a = animate(current.current, value, { duration: 0.9, ease: [0.2, 0, 0, 1], onUpdate: (v) => { current.current = v; if (ref.current) ref.current.textContent = n(Math.round(v)) } })
    return () => a.stop()
  }, [seen, value])
  return <span ref={ref}>{n(0)}</span>
}
