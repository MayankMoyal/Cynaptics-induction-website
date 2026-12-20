import { AnimatePresence, m } from 'framer-motion'
import { useSyncExternalStore } from 'react'

interface Toast { id: number; text: string; tone: 'info' | 'success' | 'error' }
let toasts: Toast[] = []
let seq = 0
const subs = new Set<() => void>()
const emit = () => subs.forEach((f) => f())

export function toast(text: string, tone: Toast['tone'] = 'info') {
  const id = ++seq
  toasts = [...toasts, { id, text, tone }]
  emit()
  setTimeout(() => { toasts = toasts.filter((t) => t.id !== id); emit() }, 4500)
}

export function Toaster() {
  const list = useSyncExternalStore((cb) => { subs.add(cb); return () => subs.delete(cb) }, () => toasts)
  return (
    <div aria-live="polite" className="pointer-events-none fixed bottom-4 left-1/2 z-[60] flex w-[min(92vw,420px)] -translate-x-1/2 flex-col gap-2">
      <AnimatePresence>
        {list.map((t) => (
          <m.div
            key={t.id} layout initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 10 }}
            className="pointer-events-auto flex items-center gap-3 rounded-md border border-navy-700 bg-navy-900 px-4 py-3 text-sm text-white shadow-[0_16px_32px_-16px_#111a2e80]"
          >
            <span aria-hidden className={`h-2 w-2 shrink-0 rounded-full ${t.tone === 'success' ? 'bg-lime' : t.tone === 'error' ? 'bg-coral' : 'bg-sky-500'}`} />{t.text}
          </m.div>
        ))}
      </AnimatePresence>
    </div>
  )
}
