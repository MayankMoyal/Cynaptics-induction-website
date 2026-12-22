import { Download, Upload } from 'lucide-react'
import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError, errorMessage } from '../../api'
import { Button, Field } from '../../components/ui'
import { toast } from '../../components/toast'
import { AdminTitle } from '../AdminApp'
import { useConfirm } from '../components/Confirm'
import { DataTable } from '../components/DataTable'
import { Stat } from '../components/Stat'

type Summary = { assigned: number; waiting: number; without: number }
type Result = { imported: number; unmatched: string[] }
const TEMPLATE = 'student_email,roll_number,mentor_name,mentor_phone,mentor_email\n,240001001,Asha Rao,+91 98765 43210,asha@iiti.ac.in\ncse240001002@iiti.ac.in,,Ravi Kumar,,ravi@iiti.ac.in\n'

function template() {
  const url = URL.createObjectURL(new Blob([TEMPLATE], { type: 'text/csv' }))
  const a = Object.assign(document.createElement('a'), { href: url, download: 'mentors-template.csv' })
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const useMentorSummary = () =>
  useQuery<Summary, ApiError>({ queryKey: ['admin', 'mentors', 'summary'], queryFn: () => api.get('/admin/mentors/summary') })

export default function Mentors() {
  const qc = useQueryClient()
  const summary = useMentorSummary()
  const confirm = useConfirm()
  const [csv, setCsv] = useState('')
  const [file, setFile] = useState('')
  const [reason, setReason] = useState('')
  const [replace, setReplace] = useState(false)
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<{ field: string; message: string }[]>([])
  const [result, setResult] = useState<Result | null>(null)

  async function choose(f?: File) {
    if (!f) return
    if (f.size > 1_000_000) { toast('Use a CSV under 1 MB', 'error'); return }
    setCsv(await f.text()); setFile(f.name); setErrors([]); setResult(null)
  }
  function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!replace) { run().catch((err) => toast(errorMessage(err), 'error')); return }
    confirm({ section: 'mentors', target: 'all', action: 'replace', quick: true, danger: true, title: 'Replace all mentor assignments',
      description: `Every existing assignment is removed and ${file} takes its place.`, send: run })
  }
  async function run() {
    setBusy(true); setErrors([]); setResult(null)
    try {
      const r = await api.post<Result>('/admin/mentors/import', { csv, replace, reason })
      setResult(r)
      toast(`Imported ${r.imported} mentor assignment${r.imported === 1 ? '' : 's'}`, 'success')
      await qc.invalidateQueries({ queryKey: ['admin'] })
    } catch (err) {
      setErrors(err instanceof ApiError ? err.fieldErrors : [])
      throw err
    } finally { setBusy(false) }
  }
  const s = summary.data
  return (
    <div>
      <AdminTitle title="Mentors" sub="Each student sees their mentor's name, phone and email on My info and in the CLI." />
      <div className="mb-4 grid gap-4 sm:grid-cols-3">
        <Stat label="Assigned" value={s?.assigned} note="Mentor assignments" />
        <Stat label="Waiting" value={s?.waiting} note="Assigned, not signed in yet" index={1} />
        <Stat label="Without a mentor" value={s?.without} note="Registered students" index={2} />
      </div>
      <form onSubmit={submit} className="panel mb-6 space-y-4 p-5 text-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="panel-title">Import from CSV</h2>
          <Button type="button" variant="outline" onClick={template}><Download className="h-4 w-4" aria-hidden /> Template</Button>
        </div>
        <p className="text-navy-500">Match each student by <code>student_email</code> or <code>roll_number</code>. Students who have not signed in yet see their mentor as soon as they register. A file with any invalid row imports nothing.</p>
        <Field label="CSV file">{(id) => (
          <label htmlFor={id} className="flex cursor-pointer items-center gap-3 rounded-token border border-dashed border-navy-300 p-4 hover:bg-paper">
            <Upload className="h-4 w-4" aria-hidden /> <span>{file || 'Choose mentors.csv'}</span>
            <input id={id} type="file" accept=".csv,text/csv" className="sr-only" onChange={(e) => choose(e.target.files?.[0])} />
          </label>)}</Field>
        <Field label="Reason (for the audit log)">{(id) => (
          <input id={id} required minLength={10} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)}
            className="field" placeholder="Mentor list from the club, round 1" />)}</Field>
        <label className="flex items-center gap-2"><input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} /> Replace all existing assignments</label>
        <Button type="submit" loading={busy} disabled={!csv}>Import</Button>
        {errors.length > 0 && <ul role="alert" className="max-h-60 space-y-1 overflow-auto rounded-md border border-coral/50 bg-coral/10 p-3 font-mono text-xs">
          {errors.map((e) => <li key={e.field}><b>{e.field}</b> · {e.message}</li>)}</ul>}
        {result && <p role="status" className="text-navy-700">Imported {result.imported}.{result.unmatched.length > 0 && <> Not signed in yet: {result.unmatched.join(', ')}{result.unmatched.length === 50 ? '…' : ''}</>}</p>}
      </form>
      <DataTable section="mentors" defaultColumns={['student_email', 'roll_number', 'mentor_name', 'mentor_phone', 'mentor_email', 'updated_by', 'updated_at']}
        placeholder="Search students or mentors" />
    </div>
  )
}

type Mentor = { name: string; email: string | null; phone: string | null } | null

/** Shown in a student's drawer on the Students page. */
export function MentorForm({ uid }: { uid: string }) {
  const qc = useQueryClient()
  const key = ['admin', 'mentors', 'user', uid]
  const q = useQuery<Mentor, ApiError>({ queryKey: key, queryFn: () => api.get(`/admin/mentors/user/${encodeURIComponent(uid)}`) })
  const [draft, setDraft] = useState<{ name: string; phone: string; email: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const value = draft ?? { name: q.data?.name ?? '', phone: q.data?.phone ?? '', email: q.data?.email ?? '' }
  async function save(remove = false) {
    setBusy(true); setError('')
    try {
      const url = `/admin/mentors/user/${encodeURIComponent(uid)}`
      await (remove ? api.del(url) : api.put(url, value))
      setDraft(null)
      toast(remove ? 'Mentor removed' : 'Mentor saved', 'success')
      await qc.invalidateQueries({ queryKey: ['admin'] })
    } catch (err) { setError(errorMessage(err)) } finally { setBusy(false) }
  }
  return (
    <section>
      <h3 className="mb-3 panel-title">Mentor</h3>
      <form className="grid gap-3 sm:grid-cols-3" onSubmit={(e) => { e.preventDefault(); save() }}>
        {(['name', 'phone', 'email'] as const).map((k) => (
          <Field key={k} label={{ name: 'Name', phone: 'Phone / WhatsApp', email: 'Email' }[k]}>{(id) => (
            <input id={id} className="field" value={value[k]} required={k === 'name'} type={k === 'email' ? 'email' : 'text'}
              onChange={(e) => setDraft({ ...value, [k]: e.target.value })} />)}</Field>))}
        <div className="flex gap-2 sm:col-span-3">
          <Button type="submit" loading={busy}>Save mentor</Button>
          {q.data && <Button type="button" variant="outline" disabled={busy} onClick={() => save(true)}>Remove</Button>}
        </div>
        {error && <p role="alert" className="text-xs font-medium text-navy-900 sm:col-span-3">{error}</p>}
      </form>
    </section>
  )
}
