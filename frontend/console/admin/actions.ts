import type { ValueSpec } from './components/Confirm'

export interface ActionDef { action: string; label: string; value?: ValueSpec; danger?: boolean }

export const USER_ACTIONS: ActionDef[] = [
  { action: 'warn', label: 'Warn', value: { kind: 'textarea', label: 'Warning message (sent privately)' } },
  { action: 'message', label: 'Message', value: { kind: 'textarea', label: 'Message text' } },
  { action: 'note', label: 'Note', value: { kind: 'textarea', label: 'Internal note' } },
  { action: 'name', label: 'Rename', value: { kind: 'text', label: 'New display name', pattern: /^.{2,40}$/, patternMessage: '2–40 characters.' } },
  { action: 'grant', label: 'Grant', value: { kind: 'number', label: 'Extra submissions', min: 1, max: 100 } },
  { action: 'reset', label: 'Reset quota' },
  { action: 'hide', label: 'Hide' },
  { action: 'unhide', label: 'Unhide' },
  { action: 'reinstate', label: 'Reinstate' },
  { action: 'disqualify', label: 'Disqualify', danger: true },
  { action: 'ban', label: 'Ban', danger: true },
]

export const SUBMISSION_ACTIONS: ActionDef[] = [
  { action: 'priority', label: 'Priority', value: { kind: 'number', label: 'Priority (0–1000)', min: 0, max: 1000 } },
  { action: 'retry', label: 'Retry' },
  { action: 'refund', label: 'Refund' },
  { action: 'cancel', label: 'Cancel', danger: true },
  { action: 'invalidate', label: 'Invalidate', danger: true },
  { action: 'reinstate', label: 'Reinstate' },
]

/** User/submission actions available from inside an integrity case (linked with case: id). */
export const CASE_USER_ACTIONS = USER_ACTIONS.filter((a) => ['warn', 'disqualify', 'ban', 'reinstate'].includes(a.action))
export const CASE_SUBMISSION_ACTIONS = SUBMISSION_ACTIONS.filter((a) => ['invalidate', 'reinstate'].includes(a.action))
