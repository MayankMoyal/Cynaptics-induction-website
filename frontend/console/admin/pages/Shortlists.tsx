import { useQuery } from '@tanstack/react-query'
import { Download } from 'lucide-react'
import { useState } from 'react'
import { api, ApiError, download, errorMessage } from '../../api'
import { Button, ErrorPanel, Field, Markdown, Terminal } from '../../components/ui'
import { toast } from '../../components/toast'
import { AdminTitle } from '../AdminApp'
import { useConfirm } from '../components/Confirm'
import { ActionMenu, DataTable } from '../components/DataTable'
import { cell, dataPath, PAGE_SIZE, useInvalidateAdmin, type Row } from '../lib'

export default function Shortlists() {
  const [f, setF] = useState({ name: '', top: 20, minimum: 0, private: true, message_md: '' })
  const [fe, setFe] = useState<Record<string, string>>({})
  const [err, setErr] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [sel, setSel] = useState<Row | null>(null)
  const invalidate = useInvalidateAdmin()
  const confirm = useConfirm()

  async function create() {
    const e: Record<string, string> = {}
    if (!f.name.trim()) e.name = 'Name is required.'
    if (!Number.isInteger(f.top) || f.top < 1) e.top = 'Top must be a positive integer.'
    if (!(f.minimum >= 0 && f.minimum <= 1)) e.minimum = 'Minimum score must be between 0 and 1.'
    setFe(e); setErr(null)
    if (Object.keys(e).length) return
    setBusy(true)
    try { await api.post('/admin/shortlists', { ...f, name: f.name.trim() }); toast('Draft shortlist generated', 'success'); invalidate() }
    catch (e2) { if (e2 instanceof ApiError && e2.fieldErrors.length) setFe(Object.fromEntries(e2.fieldErrors.map((x) => [x.field, x.message]))); setErr(e2) }
    finally { setBusy(false) }
  }

  const members=useQuery({
    queryKey:['admin','entries',sel?.id],enabled:!!sel,
    queryFn:async()=>{
      const entries:Row[]=[]
      for(let offset=0;;offset+=PAGE_SIZE){
        const page=await api.get<Row[]>(dataPath('entries',String(sel?.id),offset))
        entries.push(...page.filter(r=>r.shortlist_id===sel?.id))
        if(page.length<PAGE_SIZE)break
      }
      return entries.sort((a,b)=>Number(a.rank)-Number(b.rank))
    }
  })
  const names = (members.data || []).map((x) => `${cell(x.student ?? x.user_id)} · ${cell(x.score, 'score')}`)
  const act = (id: string, action: string, label: string, value?: Parameters<typeof confirm>[0]['value'], danger?: boolean) =>
    ({ label, danger, onClick: () => confirm({ section: 'shortlists', target: id, action, title: `${label} · shortlist ${id}`, value, danger,
      description: action === 'publish' ? 'Publishing notifies all active students.' : undefined }) })

  return (
    <div className="space-y-6">
      <AdminTitle title="Shortlists" sub="Generate a draft from the scores, adjust it, then publish it to students. Select a row to preview it." />
      <form className="panel grid gap-3 p-5 md:grid-cols-4" onSubmit={(e) => { e.preventDefault(); create() }}>
        <h2 className="panel-title md:col-span-4">New shortlist</h2>
        <Field label="Name" error={fe.name}>{(id) => <input id={id} className="field" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />}</Field>
        <Field label="Top N" error={fe.top}>{(id) => <input id={id} type="number" min={1} className="field" value={f.top} onChange={(e) => setF({ ...f, top: Number(e.target.value) })} />}</Field>
        <Field label="Minimum score (0–1)" error={fe.minimum}>{(id) => <input id={id} type="number" step="0.01" min={0} max={1} className="field" value={f.minimum} onChange={(e) => setF({ ...f, minimum: Number(e.target.value) })} />}</Field>
        <label className="flex items-end gap-2 pb-2 text-sm"><input type="checkbox" checked={f.private} onChange={(e) => setF({ ...f, private: e.target.checked })} /> Rank by private split</label>
        <div className="md:col-span-4"><Field label="Message to students (Markdown)">{(id) => <textarea id={id} className="field min-h-24 font-mono text-sm" value={f.message_md} onChange={(e) => setF({ ...f, message_md: e.target.value })} />}</Field></div>
        {err != null && <div className="md:col-span-4"><ErrorPanel error={err} /></div>}
        <div><Button type="submit" loading={busy}>Generate draft</Button></div>
      </form>

      <DataTable section="shortlists" defaultColumns={['id', 'name', 'status', 'version', 'published_at', 'created_by']} onRowClick={setSel}
        actions={(r) => { const id = String(r.id); return <ActionMenu items={[
          act(id, 'add', 'Add', { kind: 'text', label: 'User ID' }),
          act(id, 'remove', 'Remove', { kind: 'text', label: 'User ID' }),
          act(id, 'move', 'Move', { kind: 'text', label: 'User ID,rank', pattern: /^[^,\s]+,\d+$/, patternMessage: 'Use the format user ID,rank' }),
          act(id, 'publish', 'Publish'),
          act(id, 'unpublish', 'Unpublish', undefined, true),
          { label: 'CSV', onClick: () => download(`/admin/shortlists/${id}/export`, `shortlist-${id}.csv`).catch((e) => toast(errorMessage(e), 'error')) },
        ].filter(item=>r.status==='draft'?item.label!=='Unpublish':item.label==='CSV'||item.label===(r.status==='published'?'Unpublish':'Publish'))} /> }} />

      {sel && (
        <section className="panel p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="panel-title">Student preview · {cell(sel.name)}</h2>
            <button onClick={() => download(`/admin/shortlists/${sel.id}/export`, `shortlist-${sel.id}.csv`).catch((e) => toast(errorMessage(e), 'error'))} className="btn-quiet"><Download className="h-4 w-4" aria-hidden /> CSV</button>
          </div>
          <Terminal title="student preview">
            <div className="text-xl font-medium text-white">{cell(sel.name)}</div>
            {sel.message_md ? <Markdown className="mt-2 !text-navy-300">{String(sel.message_md)}</Markdown> : null}
            <ol className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {names.map((n, i) => <li key={n + i} className="rounded-token border border-navy-700 px-3 py-2 font-mono text-sm text-white"><span className="mr-3 text-xs text-sky-500">{String(i + 1).padStart(2, '0')}</span>{n}</li>)}
            </ol>
            {names.length === 0 && <p className="mt-3 text-sm text-navy-300">{members.isLoading?'Loading students…':members.isError?'Could not load the students.':'No eligible students.'}</p>}
          </Terminal>
        </section>
      )}
    </div>
  )
}
