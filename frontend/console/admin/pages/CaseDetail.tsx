import { useMutation } from '@tanstack/react-query'
import { ArrowLeft, Eye, ShieldCheck } from 'lucide-react'
import { lazy, Suspense, useMemo } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../../api'
import { Button, ErrorPanel, Spinner } from '../../components/ui'
import { CASE_SUBMISSION_ACTIONS, CASE_USER_ACTIONS } from '../actions'
import { AdminTitle } from '../AdminApp'
import { useConfirm } from '../components/Confirm'
import { ActionMenu } from '../components/DataTable'
import { cell, useAdminData, type Row } from '../lib'
import { Sev } from './Overview'
import { SubmissionActions } from './Submissions'
import { UserActions } from './Users'

const EvidenceDiff = lazy(() => import('../components/EvidenceDiff'))

interface Evidence { id: number | string; files: Record<string, string> }

export default function CaseDetail() {
  const { id = '' } = useParams()
  const confirm = useConfirm()
  const cases = useAdminData('cases', id)
  const members = useAdminData('members', id)
  const actions = useAdminData('actions', id)
  const c = (cases.data?.rows ?? []).find((r) => String(r.id) === id)
  const byCase = (rows?: Row[]) => (rows ?? []).filter((r) => String(r.case_id ?? r.case ?? '') === id)
  const memberRows = useMemo(() => byCase(members.data?.rows).sort((a, b) => Number(a.submission_id) - Number(b.submission_id)), [members.data]) // eslint-disable-line react-hooks/exhaustive-deps
  const actionRows = byCase(actions.data?.rows)
  const evidence = useMutation({ mutationFn: () => api.get<Evidence[]>(`/admin/cases/${id}/evidence`) })

  const caseAct = (action: string, label: string, value?: Parameters<typeof confirm>[0]['value'], danger?: boolean) =>
    ({ label, danger, onClick: () => confirm({ section: 'cases', target: id, action, title: `${label} case ${id}`, value, danger }) })

  return (
    <div className="space-y-4">
      <Link to="/admin/cases" className="inline-flex items-center gap-1 text-sm font-medium text-navy-500"><ArrowLeft className="h-4 w-4" aria-hidden /> Cases</Link>
      <AdminTitle title={`Case ${id}`} sub={c ? <span className="inline-flex items-center gap-2"><Sev s={String(c.severity)} /> {cell(c.status)} · assigned {cell(c.assignee)}</span> : undefined}>
        <ActionMenu items={[
          caseAct('assign', 'Assign', { kind: 'text', label: 'Admin email', pattern: /^[^@\s]+@[^@\s]+$/, patternMessage: 'Enter an email.' }),
          caseAct('note', 'Note', { kind: 'textarea', label: 'Note' }),
          caseAct('dismiss', 'Dismiss'),
          caseAct('confirm', 'Confirm', undefined, true),
        ]} />
      </AdminTitle>
      {cases.error && <ErrorPanel error={cases.error} />}

      {c && (
        <section className="panel p-5">
          <h2 className="mb-3 panel-title">Reason codes</h2>
          <ReasonCodes c={c} />
        </section>
      )}

      <section className="panel p-5">
        <h2 className="mb-3 panel-title">Members (earliest first)</h2>
        {members.isPending ? <Spinner /> : memberRows.length === 0 ? <p className="text-sm text-muted">No members.</p> : (
          <ul className="space-y-3">
            {memberRows.map((m, i) => (
              <li key={i} className="rounded-md border border-line p-4">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  {i === 0 && <span className="caps rounded-[4px] bg-sky-100 px-2 py-1 text-navy-900">Earliest</span>}
                  <span className="font-mono font-medium text-navy-900">{cell(m.display_name ?? m.uid)}</span>
                  <span className="font-mono text-xs text-muted">{cell(m.uid)} · submission #{cell(m.submission_id)} · {m.is_earliest?'Earlier submission':'Later submission'}</span>
                </div>
                {m.similarity != null && <Similarity s={m.similarity} />}
                <div className="mt-2 flex flex-wrap gap-4">
                  <div><div className="mb-1 text-xs font-medium text-navy-500">User</div><UserActions uid={String(m.uid)} caseId={id} only={CASE_USER_ACTIONS} /></div>
                  {m.submission_id != null && <div><div className="mb-1 text-xs font-medium text-navy-500">Submission</div><SubmissionActions id={String(m.submission_id)} caseId={id} only={CASE_SUBMISSION_ACTIONS} /></div>}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="panel p-5">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <h2 className="panel-title">Evidence</h2>
          <span className="inline-flex items-center gap-1 text-xs font-medium text-navy-500"><ShieldCheck className="h-4 w-4" aria-hidden /> Access is logged</span>
        </div>
        {!evidence.data && <Button onClick={() => evidence.mutate()} loading={evidence.isPending}><Eye className="h-4 w-4" aria-hidden /> Load source evidence</Button>}
        {evidence.error && <ErrorPanel error={evidence.error} />}
        {evidence.data && <Suspense fallback={<Spinner label="Loading diff viewer" />}><EvidenceDiff items={evidence.data} /></Suspense>}
      </section>

      <section className="panel p-5">
        <h2 className="mb-3 panel-title">Action history</h2>
        {actionRows.length === 0 ? <p className="text-sm text-muted">No actions yet.</p> : (
          <ol className="space-y-1 font-mono text-xs">{actionRows.map((a, i) => <li key={i}>{cell(a.created_at)} · <b>{cell(a.actor)}</b> · {cell(a.action)} · {cell(a.reason)}</li>)}</ol>
        )}
      </section>
    </div>
  )
}

function ReasonCodes({ c }: { c: Row }) {
  const raw = c.reasons ?? c.reason_codes ?? c.signals
  const list: string[] = Array.isArray(raw) ? raw.map(String) : raw && typeof raw === 'object' ? Object.entries(raw).map(([k, v]) => `${k}: ${cell(v)}`) : raw ? [String(raw)] : []
  const keys = ['submission_uuid', 'code_uuid', 'weights_uuid']
  return (
    <div className="flex flex-wrap gap-2">
      {keys.filter((k) => c[k] != null).map((k) => <span key={k} className="rounded-[4px] border border-line px-2 py-1 font-mono text-xs">{k}: {cell(c[k])}</span>)}
      {list.map((l) => <span key={l} className="rounded-[4px] bg-sky-100 px-2 py-1 font-mono text-xs text-navy-900">{l}</span>)}
      {keys.every((k) => c[k] == null) && list.length === 0 && <span className="text-sm text-muted">None recorded.</span>}
    </div>
  )
}

function Similarity({ s }: { s: unknown }) {
  let o: Record<string, unknown> = {}
  try { o = typeof s === 'string' ? JSON.parse(s) : (s as Record<string, unknown>) } catch { return <code className="text-xs">{String(s)}</code> }
  return (
    <div className="mt-2 flex flex-wrap gap-3">
      {Object.entries(o).map(([k, v]) => (
        <div key={k} className="min-w-36">
          <div className="mb-1 text-xs font-medium text-navy-500">{k.replace(/_/g, ' ')}</div>
          {typeof v === 'number' && v <= 1 ? (
            <div className="flex items-center gap-2"><div className="h-2 w-24 overflow-hidden rounded-full bg-paper"><div className="h-full bg-sky-700" style={{ width: `${v * 100}%` }} /></div><span className="font-mono text-xs">{(v * 100).toFixed(1)}%</span></div>
          ) : <span className="font-mono text-xs">{cell(v)}</span>}
        </div>
      ))}
    </div>
  )
}
