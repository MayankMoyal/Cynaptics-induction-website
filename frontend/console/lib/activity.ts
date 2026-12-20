import { useSyncExternalStore } from 'react'

/**
 * Poll rate shared by every live query:
 *   5 s while the user is active, 30 s after 60 s with no input, paused while hidden.
 */
export const ACTIVE_MS = 5_000
export const IDLE_MS = 30_000
const IDLE_AFTER = 60_000

type State = 'active' | 'idle' | 'hidden'
let state: State = typeof document !== 'undefined' && document.hidden ? 'hidden' : 'active'
let lastInput = Date.now()
const subs = new Set<() => void>()
const set = (s: State) => { if (s !== state) { state = s; subs.forEach((f) => f()) } }

if (typeof window !== 'undefined') {
  const bump = () => { lastInput = Date.now(); if (!document.hidden) set('active') }
  for (const ev of ['pointermove', 'pointerdown', 'keydown', 'scroll', 'touchstart', 'wheel'])
    window.addEventListener(ev, bump, { passive: true })
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) set('hidden')
    else { lastInput = Date.now(); set('active') }
  })
  setInterval(() => {
    if (!document.hidden && Date.now() - lastInput > IDLE_AFTER) set('idle')
  }, 5_000)
}

export function getActivity(): State { return state }
export function useActivity(): State {
  return useSyncExternalStore((cb) => { subs.add(cb); return () => subs.delete(cb) }, () => state, () => 'active')
}

/** For TanStack Query refetchInterval. Returns false (paused) while hidden. */
export function usePollInterval(enabled = true): number | false {
  const s = useActivity()
  if (!enabled || s === 'hidden') return false
  return s === 'idle' ? IDLE_MS : ACTIVE_MS
}
