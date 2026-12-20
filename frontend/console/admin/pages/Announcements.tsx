import { useState } from 'react'
import { api, ApiError } from '../../api'
import { Button, ErrorPanel, Field, Markdown } from '../../components/ui'
import { toast } from '../../components/toast'
import { fromLocalInput, toLocalInput } from '../../lib/format'
import { AdminTitle, SubNav } from '../AdminApp'
import { useConfirm } from '../components/Confirm'
import { ActionMenu, DataTable } from '../components/DataTable'
import { useAdminData, useInvalidateAdmin, type Row } from '../lib'

interface Draft {
  id?: number
  title: string
  body_md: string
  level: 'info' | 'warning' | 'critical'
  audience: 'all' | 'users' | 'shortlisted'
  audience_user_ids: string[]
  status: 'draft' | 'scheduled' | 'published' | 'archived'
  pinned: boolean
  publish_at: string
  expire_at: string
}
const EMPTY: Draft = { title: '', body_md: '', level: 'info', audience: 'all', audience_user_ids: [], status: 'draft', pinned: false, publish_at: '', expire_at: '' }

const fromRow = (r: Row): Draft => ({
  id: Number(r.id), title: String(r.title ?? ''), body_md: String(r.body_md ?? ''), level: (r.level as Draft['level']) ?? 'info',
  audience: (r.audience as Draft['audience']) ?? 'all', audience_user_ids: Array.isArray(r.audience_user_ids) ? (r.audience_user_ids as string[]) : [],
  status: (r.status as Draft['status']) ?? 'draft', pinned: !!r.pinned, publish_at: toLocalInput(r.publish_at as number), expire_at: toLocalInput(r.expire_at as number),
})

export default function Announcements() {
  const [d, setD] = useState<Draft>(EMPTY)
  const [err, setErr] = useState<unknown>(null)
  const [fe, setFe] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const invalidate = useInvalidateAdmin()
  const confirm = useConfirm()
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((o) => ({ ...o, [k]: v }))

  function validate(x: Draft) {
    const e: Record<string, string> = {}
    if (!x.title.trim()) e.title = 'Title is required.'
    if (x.title.length > 160) e.title = 'At most 160 characters.'
    if (x.body_md.length > 16000) e.body_md = 'At most 16,000 characters.'
    const p = fromLocalInput(x.publish_at), ex = fromLocalInput(x.expire_at)
    if (p && ex && ex <= p) e.expire_at = 'Expiry must be after the publish time.'
    if (x.status === 'scheduled' && !p) e.publish_at = 'Scheduled announcements need a publish time.'
    if (x.audience === 'users' && x.audience_user_ids.length === 0) e.audience_user_ids = 'Pick at least one user.'
    return e
  }

  async function save(x: Draft) {
    setErr(null)
    const e = validate(x)
    setFe(e)
    if (Object.keys(e).length) return
    setBusy(true)
    try {
      const body = {
        ...(x.id ? { id: x.id } : {}), title: x.title.trim(), body_md: x.body_md, level: x.level, audience: x.audience,
        audience_user_ids: x.audience === 'users' ? x.audience_user_ids : [], status: x.status, pinned: x.pinned,
        publish_at: fromLocalInput(x.publish_at) ?? undefined, expire_at: fromLocalInput(x.expire_at) ?? undefined,
      }
      await api.post('/admin/announcements', body)
      toast('Announcement saved', 'success'); invalidate(); setD(EMPTY)
    } catch (e2) {
      if (e2 instanceof ApiError && e2.fieldErrors.length) setFe(Object.fromEntries(e2.fieldErrors.map((f) => [f.field, f.message])))
      setErr(e2)
    } finally { setBusy(false) }
  }

  return (
    <div className="space-y-6">
      <SubNav group="comms" />
      <AdminTitle title="Announcements" />
      <div className="grid gap-4 xl:grid-cols-2">
        <form className="space-y-3 panel p-5" onSubmit={(e) => { e.preventDefault(); save(d) }}>
          <div className="panel-title">{d.id ? `Editing #${d.id}` : 'New announcement'}</div>
          <Field label={`Title (${d.title.length}/160)`} error={fe.title}>{(id) => <input id={id} className="field" value={d.title} maxLength={160} onChange={(e) => set('title', e.target.value)} />}</Field>
          <Field label={`Body (Markdown, ${d.body_md.length}/16000)`} error={fe.body_md}>{(id) => <textarea id={id} className="field min-h-48 font-mono text-sm" value={d.body_md} onChange={(e) => set('body_md', e.target.value)} />}</Field>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Level">{(id) => <select id={id} className="field" value={d.level} onChange={(e) => set('level', e.target.value as Draft['level'])}><option>info</option><option>warning</option><option>critical</option></select>}</Field>
            <Field label="Audience">{(id) => <select id={id} className="field" value={d.audience} onChange={(e) => set('audience', e.target.value as Draft['audience'])}><option>all</option><option>users</option><option>shortlisted</option></select>}</Field>
            <Field label="Status">{(id) => <select id={id} className="field" value={d.status} onChange={(e) => set('status', e.target.value as Draft['status'])}><option>draft</option><option>scheduled</option><option>published</option><option>archived</option></select>}</Field>
          </div>
          {d.audience === 'users' && <UserPicker value={d.audience_user_ids} onChange={(v) => set('audience_user_ids', v)} error={fe.audience_user_ids} />}
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Publish at" error={fe.publish_at}>{(id) => <input id={id} type="datetime-local" className="field" value={d.publish_at} onChange={(e) => set('publish_at', e.target.value)} />}</Field>
            <Field label="Expire at" error={fe.expire_at}>{(id) => <input id={id} type="datetime-local" className="field" value={d.expire_at} onChange={(e) => set('expire_at', e.target.value)} />}</Field>
          </div>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={d.pinned} onChange={(e) => set('pinned', e.target.checked)} /> Pinned</label>
          {err != null && <ErrorPanel error={err} />}
          <div className="flex gap-2"><Button type="submit" loading={busy}>Save</Button>{d.id && <button type="button" className="text-sm" onClick={() => setD(EMPTY)}>New instead</button>}</div>
        </form>
        <div className="self-start overflow-hidden rounded-lg border border-navy-700 bg-navy-900 text-white"><div className="flex h-9 items-center gap-2 border-b border-navy-700 bg-navy-800 px-4"><span className="h-2.5 w-2.5 rounded-full bg-coral" /><span className="h-2.5 w-2.5 rounded-full bg-amber" /><span className="h-2.5 w-2.5 rounded-full bg-lime" /><span className="ml-2 font-mono text-xs text-navy-300">student preview</span></div><div className="p-6">
          <p className="mb-3 font-mono text-xs text-navy-300"><span className="text-sky-500">❯</span> cynaptics news --latest</p>
          <div className="text-xl font-medium text-white">{d.title || 'Title'}</div>
          <Markdown className="mt-3 !text-navy-300">{d.body_md || 'Body preview'}</Markdown>
        </div></div>
      </div>
      <DataTable section="announcements" defaultColumns={['id', 'title', 'level', 'audience', 'status', 'pinned', 'publish_at', 'expire_at']} onRowClick={(r) => setD(fromRow(r))}
        actions={(r) => <ActionMenu items={[
          { label: 'Edit', onClick: () => setD(fromRow(r)) },
          { label: 'Publish', onClick: () => confirm({ section: 'announcements', target: String(r.id), action: 'publish', title: 'Publish announcement' }) },
          { label: 'Archive', onClick: () => confirm({ section: 'announcements', target: String(r.id), action: 'archive', title: 'Archive announcement' }) },
          { label: 'Delete', danger: true, onClick: () => confirm({ section: 'announcements', target: String(r.id), action: 'delete', title: 'Delete announcement', danger: true }) },
        ]} />} />
    </div>
  )
}

function UserPicker({ value, onChange, error }: { value: string[]; onChange: (v: string[]) => void; error?: string }) {
  const [q, setQ] = useState('')
  const users = useAdminData('users', q, 0, q.length >= 2)
  return (
    <div className="space-y-2">
      <Field label="Audience users" error={error}>{(id) => <input id={id} className="field" placeholder="Search users (2+ characters)" value={q} onChange={(e) => setQ(e.target.value)} />}</Field>
      {q.length >= 2 && (
        <ul className="max-h-40 overflow-y-auto rounded-token border border-line">
          {(users.data?.rows ?? []).slice(0, 30).map((u) => {
            const uid = String(u.uid)
            const on = value.includes(uid)
            return <li key={uid}><label className="flex items-center gap-2 px-2 py-1 text-xs hover:bg-paper"><input type="checkbox" checked={on} onChange={() => onChange(on ? value.filter((x) => x !== uid) : [...value, uid])} /> {String(u.display_name ?? '')} <span className="font-mono text-muted">{String(u.email ?? uid)}</span></label></li>
          })}
        </ul>
      )}
      {value.length > 0 && <div className="flex flex-wrap gap-1">{value.map((v) => <button type="button" key={v} onClick={() => onChange(value.filter((x) => x !== v))} className="rounded-token bg-paper px-2 py-0.5 font-mono text-[11px]">{v} ×</button>)}</div>}
    </div>
  )
}
