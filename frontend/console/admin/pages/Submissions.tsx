import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { SUBMISSION_ACTIONS } from '../actions'
import { AdminTitle, SubNav } from '../AdminApp'
import { useConfirm } from '../components/Confirm'
import { ActionMenu, DataTable } from '../components/DataTable'

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

export default function Submissions() {
  const [params, setParams] = useSearchParams()
  const [uuid, setUuid] = useState(params.get('uuid') ?? '')
  const active = UUID_RE.test(uuid.trim()) ? uuid.trim() : ''
  return (
    <div>
      <SubNav group="submissions" />
      <AdminTitle title="Submissions" sub="Paste a UUID to see every submission that has it." />
      <label className="mb-3 block max-w-xl">
        <span className="mb-2 block label text-navy-900">UUID search</span>
        <input className="field font-mono text-sm" placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx" value={uuid}
          onChange={(e) => { setUuid(e.target.value); const v = e.target.value.trim(); setParams(UUID_RE.test(v) ? { uuid: v } : {}, { replace: true }) }} />
      </label>
      <DataTable section="submissions" initialQuery={active}
        filter={active ? (r) => Object.values(r).some((v) => String(v).toLowerCase() === active.toLowerCase()) : undefined}
        defaultColumns={['id', 'uid', 'status', 'held', 'public_score', 'refunded', 'error_code', 'submission_uuid', 'created_at']}
        actions={(r) => <SubmissionActions id={String(r.id)} />} />
    </div>
  )
}

export function SubmissionActions({ id, caseId, only }: { id: string; caseId?: string | number; only?: typeof SUBMISSION_ACTIONS }) {
  const confirm = useConfirm()
  return <ActionMenu items={(only ?? SUBMISSION_ACTIONS).map((a) => ({
    label: a.label, danger: a.danger,
    onClick: () => confirm({
      section: 'submissions', target: id, action: a.action, title: `${a.label} submission #${id}`, value: a.value, danger: a.danger, caseId,
      description: a.action === 'retry' ? 'Retry only works while the source files still exist. If they are gone, the server will say so.' : undefined,
    }),
  }))} />
}
