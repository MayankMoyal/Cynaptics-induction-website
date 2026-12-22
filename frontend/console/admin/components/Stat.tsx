import { animate, m, useInView } from 'framer-motion'
import { ArrowRight } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'

const n = (v: number) => v.toLocaleString('en-IN')

/** One figure in a card. Overview and Mentors use the same card so numbers read alike. */
export function Stat({ label, value, note, to, link, index = 0 }: { label: string; value?: number; note: string; to?: string; link?: string; index?: number }) {
  return (
    <m.div className="panel flex flex-col p-5" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease: [0.2, 0, 0, 1], delay: 0.05 + index * 0.06 }}>
      <div className="flex items-baseline justify-between gap-2 text-sm text-navy-500">{label}{to && <Link to={to} className="inline-flex items-center gap-1 font-medium">{link} <ArrowRight className="h-4 w-4" aria-hidden /></Link>}</div>
      <div className="mt-3 text-[40px] font-medium leading-none tabular-nums text-navy-900">{value == null ? '—' : <Count value={value} />}</div>
      <div className="mt-3 text-sm text-navy-500">{note}</div>
    </m.div>
  )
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
