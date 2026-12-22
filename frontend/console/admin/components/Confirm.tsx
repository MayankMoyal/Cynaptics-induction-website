import { createContext, useCallback, useContext, useState, type ReactNode } from 'react'
import { ApiError } from '../../api'
import { Button, ErrorPanel, Field, Modal } from '../../components/ui'
import { toast } from '../../components/toast'
import { fromLocalInput } from '../../lib/format'
import { postAction, useInvalidateAdmin } from '../lib'

export interface ValueSpec {
  kind: 'text' | 'textarea' | 'number' | 'datetime' | 'select' | 'bool'
  label?: string
  min?: number
  max?: number
  pattern?: RegExp
  patternMessage?: string
  options?: { value: string; label: string }[]
  placeholder?: string
}

export interface ConfirmRequest {
  section: string
  target: string | number
  action: string
  title?: string
  description?: ReactNode
  value?: ValueSpec
  caseId?: string | number
  danger?: boolean
  /** Only a yes or no, for changes that take no reason. */
  quick?: boolean
  onDone?: (res: unknown) => void
  /** Custom sender (e.g. PUT /admin/admins). Defaults to POST /admin/action/... */
  send?: (body: { reason: string; confirmation: string; value?: string | number; case?: string | number }) => Promise<unknown>
}

const Ctx = createContext<(r: ConfirmRequest) => void>(() => {})
export const useConfirm = () => useContext(Ctx)

export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [req, setReq] = useState<ConfirmRequest | null>(null)
  const open = useCallback((r: ConfirmRequest) => setReq(r), [])
  return (
    <Ctx.Provider value={open}>
      {children}
      {req && <ConfirmDialog key={`${req.section}/${req.target}/${req.action}`} req={req} onClose={() => setReq(null)} />}
    </Ctx.Provider>
  )
}

/** Settings use a single confirmation. Other actions retain their existing safeguards. */
function ConfirmDialog({ req, onClose }: { req: ConfirmRequest; onClose: () => void }) {
  const setting = req.section === 'settings' && req.action === 'set'
  const quick = setting || !!req.quick
  const [reason, setReason] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [value, setValue] = useState(req.value?.kind === 'bool' ? '1' : '')
  const [err, setErr] = useState<unknown>(null)
  const [fieldErr, setFieldErr] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const invalidate = useInvalidateAdmin()
  const target = String(req.target)
  const v = req.value

  function parsedValue(): string | number | undefined | Error {
    if (!v) return undefined
    if (v.kind === 'number' || v.kind === 'bool') {
      const n = Number(value)
      if (value === '' || !Number.isFinite(n)) return new Error('Enter a number.')
      if (setting && !Number.isSafeInteger(n)) return new Error('Enter a whole number.')
      if (v.min !== undefined && n < v.min) return new Error(`Must be at least ${v.min}.`)
      if (v.max !== undefined && n > v.max) return new Error(`Must be at most ${v.max}.`)
      return n
    }
    if (v.kind === 'datetime') {
      const s = fromLocalInput(value)
      return s == null ? new Error('Pick a date and time.') : s
    }
    if (!value.trim()) return new Error('A value is required.')
    if (v.pattern && !v.pattern.test(value.trim())) return new Error(v.patternMessage || 'Invalid value.')
    return value.trim()
  }

  const valueResult = parsedValue()
  const ok = !(valueResult instanceof Error) && (quick ? !setting || valueResult !== undefined : reason.trim().length >= 10 && confirmation === target)

  async function submit() {
    setErr(null); setFieldErr({})
    if (!ok || busy) return
    setBusy(true)
    const body = {
      reason: setting ? `Changed ${req.title || target} to ${v?.kind === 'bool' ? (valueResult ? 'On' : 'Off') : value}` : reason.trim(),
      confirmation: setting ? target : confirmation,
      ...(v ? { value: valueResult as string | number } : {}),
      ...(req.caseId != null ? { case: req.caseId } : {})
    }
    try {
      const res = req.send ? await req.send(body) : await postAction(req.section, req.target, req.action, body)
      toast(setting ? 'Setting saved' : `${req.title || req.action} done`, 'success')
      invalidate()
      req.onDone?.(res)
      onClose()
    } catch (e) {
      if (e instanceof ApiError && e.fieldErrors.length) setFieldErr(Object.fromEntries(e.fieldErrors.map((f) => [f.field, f.message])))
      setErr(e)
    } finally { setBusy(false) }
  }

  return (
    <Modal open onClose={onClose} title={req.title || `${req.action} · ${req.section}`}>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); submit() }} data-testid="confirm-dialog">
        {req.description && <div className="text-sm text-navy-500">{req.description}</div>}
        {v && (
          <Field label={v.label || 'Value'} error={fieldErr.value || (value !== '' && valueResult instanceof Error ? valueResult.message : undefined)}>
            {(id, d) =>
              v.kind === 'textarea' ? <textarea id={id} aria-describedby={d} className="field min-h-24" value={value} onChange={(e) => setValue(e.target.value)} placeholder={v.placeholder} />
              : v.kind === 'select' ? <select id={id} aria-describedby={d} className="field" value={value} onChange={(e) => setValue(e.target.value)}><option value="">Select…</option>{v.options?.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</select>
              : v.kind === 'bool' ? <select id={id} aria-describedby={d} className="field" value={value} onChange={(e) => setValue(e.target.value)}><option value="1">On</option><option value="0">Off</option></select>
              : <input autoFocus={setting} id={id} aria-describedby={d} className="field" type={v.kind === 'number' ? 'number' : v.kind === 'datetime' ? 'datetime-local' : 'text'} min={v.min} max={v.max} value={value} onChange={(e) => setValue(e.target.value)} placeholder={v.placeholder} name="value" />
            }
          </Field>
        )}
        {!quick && <>
        <Field label="Reason (at least 10 characters, audit-logged)" error={fieldErr.reason}>
          {(id, d) => <textarea id={id} aria-describedby={d} className="field min-h-20" value={reason} onChange={(e) => setReason(e.target.value)} name="reason" />}
        </Field>
        <Field label={`Type ${target} to confirm`} error={fieldErr.confirmation}>
          {(id, d) => <input id={id} aria-describedby={d} className="field font-mono" value={confirmation} onChange={(e) => setConfirmation(e.target.value)} autoComplete="off" spellCheck={false} name="confirmation" placeholder={target} />}
        </Field>
        </>}
        {err != null && <ErrorPanel error={err} />}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" variant={req.danger ? 'danger' : 'primary'} disabled={!ok || busy} loading={busy}>{setting ? 'Confirm change' : `Confirm ${req.action}`}</Button>
        </div>
      </form>
    </Modal>
  )
}
