import { useMutation } from '@tanstack/react-query'
import { ArrowLeft, Eye, ShieldCheck } from 'lucide-react'
import { lazy, Suspense, useMemo } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../../api'
import { statusLabel } from '../../lib/labels'
import { Button, ErrorPanel, Sev, Spinner, StatusBadge, Tag } from '../../components/ui'
import { CASE_SUBMISSION_ACTIONS, CASE_USER_ACTIONS } from '../actions'
import { AdminTitle } from '../AdminApp'
import { useConfirm } from '../components/Confirm'
import { ActionMenu } from '../components/DataTable'
import { cell, useAdminData, type Row } from '../lib'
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
      <AdminTitle title={`Case ${id}`} sub={c ? <span className="inline-flex items-center gap-2"><Sev s={String(c.severity)} /> <StatusBadge status={String(c.status)} /> {c.assignee ? `Assigned to ${c.assignee}` : 'Not assigned'}</span> : undefined}>
        <ActionMenu inline items={[
          caseAct('assign', 'Assign', { kind: 'text', label: 'Admin email', pattern: /^[^@\s]+@[^@\s]+$/, patternMessage: 'Enter an email.' }),
          caseAct('note', 'Note', { kind: 'textarea', label: 'Note' }),
          caseAct('dismiss', 'Dismiss'),
          caseAct('confirm', 'Confirm', undefined, true),
        ]} />
      </AdminTitle>
      {cases.error && <ErrorPanel error={cases.error} />}

      {c && (
        <section className="panel p-5">
          <h2 className="mb-3 panel-title">Why it was flagged</h2>
          <ReasonCodes c={c} />
        </section>
      )}

      <section className="panel p-5">
        <h2 className="mb-3 panel-title">Members (earliest first)</h2>
        {members.isPending ? <Spinner /> : memberRows.length === 0 ? <p className="text-sm text-navy-500">No members.</p> : (
          <ul className="space-y-3">
            {memberRows.map((m, i) => (
              <li key={i} className="rounded-md border border-line p-4">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  {i === 0 && <Tag>Earliest</Tag>}
                  <span className="font-medium text-navy-900">{cell(m.student ?? m.uid)}</span>
                  <span className="text-xs text-navy-500">Submission #{cell(m.submission_id)}</span>
                </div>
                {m.similarity != null && <Similarity s={m.similarity} />}
                <div className="mt-2 flex flex-wrap gap-4">
                  <div><div className="mb-1 text-xs font-medium text-navy-500">Student</div><UserActions uid={String(m.uid)} caseId={id} only={CASE_USER_ACTIONS} /></div>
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
        {actionRows.length === 0 ? <p className="text-sm text-navy-500">No actions yet.</p> : (
          <ol className="space-y-1 font-mono text-xs">{actionRows.map((a, i) => <li key={i}>{cell(a.created_at, 'created_at')} · <b>{cell(a.actor)}</b> · {cell(a.action)} · {cell(a.reason)}</li>)}</ol>
        )}
      </section>
    </div>
  )
}

function ReasonCodes({ c }: { c: Row }) {
  let list: string[] = []
  try { list = (JSON.parse(String(c.reason_codes ?? '[]')) as unknown[]).map((r) => statusLabel(String(r))) } catch { list = [String(c.reason_codes)] }
  return (
    <div className="flex flex-wrap gap-2">
      {list.map((l) => <Tag key={l}>{l}</Tag>)}
      {list.length === 0 && <span className="text-sm text-navy-500">None recorded.</span>}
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
