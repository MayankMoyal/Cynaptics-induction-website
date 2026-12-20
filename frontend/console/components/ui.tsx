import { AnimatePresence, m } from 'framer-motion'
import { Check, Copy, Loader2, X } from 'lucide-react'
import { lazy, Suspense, useEffect, useId, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { ApiError } from '../api'
import { STATUS_LABEL, STATUS_TONE, type Tone } from '../lib/labels'
import type { JobStatus } from '../lib/types'

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(' ')

type Variant = 'primary' | 'ghost' | 'outline' | 'danger' | 'lime'
const VARIANT: Record<Variant, string> = {
  primary: 'bg-navy-900 text-white hover:bg-navy-700',
  lime: 'bg-sky-500 text-navy-900 hover:bg-sky-300',
  ghost: 'bg-transparent text-ink hover:bg-paper',
  outline: 'border border-line bg-white text-ink hover:bg-paper',
  danger: 'bg-coral text-navy-900 hover:bg-coral/85',
}

export function Button({ variant = 'primary', loading, className, children, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; loading?: boolean }) {
  return (
    <button
      {...rest}
      disabled={rest.disabled || loading}
      className={cx(
        'btn-pop inline-flex min-h-10 items-center justify-center gap-2 rounded-token px-4 py-2 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50',
        VARIANT[variant], className,
      )}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
      {children}
    </button>
  )
}

const TONE: Record<Tone, string> = {
  cyan: 'bg-sky-100 text-navy-900 border-transparent',
  lime: 'bg-lime/15 text-navy-900 border-transparent',
  coral: 'bg-coral/15 text-navy-900 border-transparent',
  amber: 'bg-amber/25 text-navy-900 border-transparent',
  muted: 'bg-paper text-navy-500 border-line',
}
export function Tag({ tone = 'cyan', children, className }: { tone?: Tone; children: ReactNode; className?: string }) {
  return <span className={cx('caps inline-flex items-center gap-1 rounded-[4px] border px-2 py-1 whitespace-nowrap', TONE[tone], className)}>{children}</span>
}
export function StatusBadge({ status }: { status: JobStatus }) {
  return <Tag tone={STATUS_TONE[status] ?? 'muted'}>{STATUS_LABEL[status] ?? status}</Tag>
}

/** Terminal window from the design system: traffic lights, title, prompt lines. */
export function Terminal({ title = 'cynaptics — zsh', children, className, footer }: { title?: string; children: ReactNode; className?: string; footer?: ReactNode }) {
  return (
    <div className={cx('overflow-hidden rounded-lg border border-navy-700 bg-navy-900', className)}>
      <div className="flex h-9 items-center gap-2 border-b border-navy-700 bg-navy-800 px-4">
        <span className="h-2.5 w-2.5 rounded-full bg-coral" aria-hidden />
        <span className="h-2.5 w-2.5 rounded-full bg-amber" aria-hidden />
        <span className="h-2.5 w-2.5 rounded-full bg-lime" aria-hidden />
        <span className="ml-2 truncate font-mono text-xs text-navy-300">{title}</span>
      </div>
      <div className="p-5 font-mono text-sm text-white">{children}</div>
      {footer && <div className="border-t border-navy-700 px-5 py-3 font-mono text-xs text-navy-300">{footer}</div>}
    </div>
  )
}

export function Prompt({ children }: { children: ReactNode }) {
  return <div className="text-navy-300"><span className="text-sky-500">❯</span> {children}</div>
}

export function SectionTitle({ kicker, title, children }: { kicker?: string; title: ReactNode; children?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        {kicker && <p className="prompt mb-2"><b>❯</b> {kicker}</p>}
        <h1 className="pixel text-3xl text-navy-900 sm:text-4xl">{title}</h1>
      </div>
      {children}
    </div>
  )
}

export function CopyButton({ value, label = 'Copy' }: { value: string; label?: string }) {
  const [done, setDone] = useState(false)
  return (
    <button
      type="button"
      onClick={async () => { try { await navigator.clipboard.writeText(value) } catch { /* ignore */ } setDone(true); setTimeout(() => setDone(false), 1400) }}
      className="inline-flex h-8 items-center gap-1 rounded-token px-2 text-xs font-medium text-ink hover:bg-paper"
      aria-label={done ? 'Copied' : `${label} ${value}`}
    >
      {done ? <Check className="h-3.5 w-3.5" aria-hidden /> : <Copy className="h-3.5 w-3.5" aria-hidden />}
      <span className="sr-only sm:not-sr-only">{done ? 'Copied' : label}</span>
    </button>
  )
}

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 font-mono text-sm text-navy-500">
      <Loader2 className="h-4 w-4 animate-spin text-sky-700" aria-hidden /> {label}…
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cx('rounded-token bg-line', className)} />
}

/** "Busy right now, retrying in 40 s". Calls onDone when it reaches zero. */
export function RetryCountdown({ seconds, onDone, message }: { seconds: number; onDone?: () => void; message?: string }) {
  const [left, setLeft] = useState(seconds)
  useEffect(() => { setLeft(seconds) }, [seconds])
  useEffect(() => {
    if (left <= 0) { onDone?.(); return }
    const t = setTimeout(() => setLeft((l) => l - 1), 1000)
    return () => clearTimeout(t)
  }, [left, onDone])
  return (
    <div role="status" aria-live="polite" className="flex items-center gap-3 rounded-md border border-amber/60 bg-amber/15 px-4 py-3 text-sm text-navy-900">
      <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
      <span>{message ? `${message}. ` : ''}Busy right now, retrying in <b className="font-mono">{left} s</b></span>
    </div>
  )
}

/** Friendly rendering of any error. Never shows a raw error. */
export function ErrorPanel({ error, onRetry, compact }: { error: unknown; onRetry?: () => void; compact?: boolean }) {
  const e = error instanceof ApiError ? error : null
  if (e && (e.status === 429 || e.status === 503) && e.retryAfter != null && onRetry)
    return <RetryCountdown seconds={e.retryAfter} onDone={onRetry} />
  const msg = e ? e.message : 'Something went wrong. Please try again.'
  return (
    <div role="alert" className={cx('rounded-md border border-coral/50 bg-coral/10 text-sm text-navy-900', compact ? 'px-3 py-2' : 'px-4 py-3')}>
      <span className="font-mono text-coral">✕</span> {msg}
      {onRetry && <button onClick={onRetry} className="ml-3 font-medium text-ink underline underline-offset-4">Try again</button>}
    </div>
  )
}

export function Empty({ title, children, icon }: { title: string; children?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-navy-300 bg-white px-6 py-10 text-center">
      {icon && <div className="text-navy-500">{icon}</div>}
      <div className="font-medium text-navy-900">{title}</div>
      {children && <div className="max-w-md text-sm text-navy-500">{children}</div>}
    </div>
  )
}

export function Field({ label, error, hint, children, id: idProp }: { label: string; error?: string; hint?: string; children: (id: string, describedBy?: string) => ReactNode; id?: string }) {
  const auto = useId()
  const id = idProp || auto
  const errId = `${id}-err`, hintId = `${id}-hint`
  const describedBy = [error && errId, hint && hintId].filter(Boolean).join(' ') || undefined
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="label block text-navy-900">{label}</label>
      {children(id, describedBy)}
      {hint && !error && <p id={hintId} className="text-xs text-navy-500">{hint}</p>}
      {error && <p id={errId} role="alert" className="text-xs font-medium text-navy-900"><span className="mr-1 font-mono text-coral" aria-hidden>✕</span>{error}</p>}
    </div>
  )
}

const MarkdownImpl = lazy(() => import('./MarkdownImpl'))
/** Markdown renderer; react-markdown loads lazily so it stays out of the initial bundle. */
export function Markdown({ children, className }: { children: string; className?: string }) {
  return (
    <Suspense fallback={<div className={cx('whitespace-pre-line text-sm leading-relaxed', className)}>{children}</div>}>
      <MarkdownImpl className={className}>{children}</MarkdownImpl>
    </Suspense>
  )
}

export function Drawer({ open, onClose, title, children, side = 'right', wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; side?: 'right' | 'left'; wide?: boolean }) {
  useEffect(() => {
    if (!open) return
    const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [open, onClose])
  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50" role="dialog" aria-modal="true" aria-label={title}>
          <m.div className="absolute inset-0 bg-navy-900/60" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose} />
          <m.aside
            initial={{ x: side === 'right' ? 24 : -24, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: side === 'right' ? 24 : -24, opacity: 0 }}
            transition={{ type: 'tween', duration: 0.2, ease: [0.2, 0, 0, 1] }}
            className={cx('absolute top-0 flex h-full w-full flex-col overflow-hidden border-line bg-paper text-ink shadow-[0_0_48px_#111a2e33]', side === 'right' ? 'right-0 border-l' : 'left-0 border-r', wide ? 'max-w-3xl' : 'max-w-md')}
          >
            <header className="flex h-16 items-center justify-between border-b border-line bg-white px-6">
              <h2 className="text-lg font-medium text-navy-900">{title}</h2>
              <button onClick={onClose} aria-label="Close" className="rounded-token p-2 text-navy-500 hover:bg-paper hover:text-navy-900"><X className="h-5 w-5" /></button>
            </header>
            <div className="flex-1 overflow-y-auto p-6">{children}</div>
          </m.aside>
        </div>
      )}
    </AnimatePresence>
  )
}

export function Modal({ open, onClose, title, children, className }: { open: boolean; onClose: () => void; title: string; children: ReactNode; className?: string }) {
  useEffect(() => {
    if (!open) return
    const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [open, onClose])
  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label={title}>
          <m.div className="absolute inset-0 bg-navy-900/60" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose} />
          <m.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 8 }} transition={{ duration: 0.2, ease: [0.2, 0, 0, 1] }} className={cx('relative w-full max-w-lg rounded-xl border border-line bg-white p-6 text-ink shadow-[0_24px_48px_-16px_#111a2e40]', className)}>
            <div className="mb-4 flex items-start justify-between gap-4">
              <h2 className="text-lg font-medium text-navy-900">{title}</h2>
              <button onClick={onClose} aria-label="Close" className="rounded-token p-2 text-navy-500 hover:bg-paper hover:text-navy-900"><X className="h-5 w-5" /></button>
            </div>
            {children}
          </m.div>
        </div>
      )}
    </AnimatePresence>
  )
}
