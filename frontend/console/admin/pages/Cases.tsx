import { useNavigate, useSearchParams } from 'react-router-dom'
import { statusLabel } from '../../lib/labels'
import { AdminTitle } from '../AdminApp'
import { DataTable } from '../components/DataTable'
import { SEVERITY_ORDER, type Row } from '../lib'

const SEVERITIES = ['HIGH', 'MEDIUM', 'LOW']
const STATUSES = ['OPEN', 'UNDER_REVIEW', 'CONFIRMED', 'DISMISSED']

export default function Cases() {
  const nav = useNavigate()
  const [p, setP] = useSearchParams()
  const sev = p.get('severity') ?? ''
  const st = p.get('status') ?? ''
  const set = (k: string, v: string) => { const n = new URLSearchParams(p); if (v) n.set(k, v); else n.delete(k); setP(n, { replace: true }) }
  const sel = (label: string, value: string, opts: string[], k: string) => (
    <label className="flex items-center gap-2 text-sm text-navy-500">{label}
      <select className="field h-9 w-auto py-1 text-sm" value={value} onChange={(e) => set(k, e.target.value)}>
        <option value="">All</option>{opts.map((o) => <option key={o} value={o}>{statusLabel(o)}</option>)}
      </select>
    </label>
  )
  return (
    <div>
      <AdminTitle title="Integrity" sub="Possible copying, most serious first. Open a case to compare the submissions." />
      <DataTable section="cases"
        defaultColumns={['id', 'severity', 'status', 'kind', 'members', 'assignee', 'created_at', 'updated_at']}
        toolbar={<>{sel('Severity', sev, SEVERITIES, 'severity')}{sel('Status', st, STATUSES, 'status')}</>}
        filter={(r: Row) => (!sev || r.severity === sev) && (!st || r.status === st)}
        sort={(a, b) => (SEVERITY_ORDER[String(a.severity)] ?? 9) - (SEVERITY_ORDER[String(b.severity)] ?? 9) || Number(b.created_at ?? 0) - Number(a.created_at ?? 0)}
        onRowClick={(r) => nav(`/admin/cases/${r.id}`)} />
    </div>
  )
}
