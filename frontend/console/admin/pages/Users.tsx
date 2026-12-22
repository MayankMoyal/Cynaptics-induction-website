import { Lock } from 'lucide-react'
import { useState } from 'react'
import { Drawer, StatusBadge } from '../../components/ui'
import { USER_ACTIONS } from '../actions'
import { AdminTitle } from '../AdminApp'
import { useConfirm } from '../components/Confirm'
import { ActionMenu, DataTable, Value } from '../components/DataTable'
import { cell, columnLabel, useAdminData, type Row } from '../lib'
import { MentorForm } from './Mentors'

export const isProtected = (r: Row) => r.role === 'super_admin'

export default function Users() {
  const [open, setOpen] = useState<Row | null>(null)
  return (
    <div>
      <AdminTitle title="Students" sub="Everyone who has signed in, organisers included. Select a row for the full profile and mentor." />
      <DataTable section="users" placeholder="Search students" defaultColumns={['full_name', 'display_name', 'email', 'roll_number', 'status', 'role']} onRowClick={setOpen}
        actions={(r) => isProtected(r) ? <span className="inline-flex items-center gap-1 text-xs text-navy-500"><Lock className="h-3 w-3" aria-hidden /> Protected</span> : <UserActions uid={String(r.uid)} />} />
      <Drawer open={!!open} onClose={() => setOpen(null)} title={open ? String(open.full_name || open.display_name || open.email) : 'Student'} wide>
        {open && <Profile u={open} />}
      </Drawer>
    </div>
  )
}

export function UserActions({ uid, caseId, only }: { uid: string; caseId?: string | number; only?: typeof USER_ACTIONS }) {
  const confirm = useConfirm()
  return <ActionMenu inline={!!only} items={(only ?? USER_ACTIONS).map((a) => ({ label: a.label, danger: a.danger, onClick: () => confirm({ section: 'users', target: uid, action: a.action, title: `${a.label} user`, value: a.value, danger: a.danger, caseId }) }))} />
}

function Profile({ u }: { u: Row }) {
  const uid = String(u.uid)
  const subs = useAdminData('submissions', uid)
  const notes = useAdminData('notes', uid)
  const adj = useAdminData('adjustments', uid)
  const byUid = (rows?: Row[]) => (rows ?? []).filter((r) => String(r.uid ?? r.user_id ?? r.target) === uid)
  return (
    <div className="space-y-6 text-sm">
      <dl className="grid grid-cols-[8rem_1fr] items-center gap-x-3 gap-y-1.5">
        {Object.entries(u).map(([k, v]) => <div key={k} className="contents"><dt className="text-xs text-navy-500">{columnLabel(k)}</dt><dd className="break-all font-mono text-xs"><Value k={k} v={v} /></dd></div>)}
      </dl>
      {!isProtected(u) && u.role === 'student' && <MentorForm uid={uid} />}
      {isProtected(u) ? <p className="panel flex items-center gap-2 p-4"><Lock className="h-4 w-4" aria-hidden /> Owner account: protected, no actions</p> : <UserActions uid={uid} />}
      <Joined title="Submissions" rows={byUid(subs.data?.rows)} cols={['id', 'status', 'public_score', 'held', 'refunded', 'created_at']} />
      <Joined title="Notes" rows={byUid(notes.data?.rows)} cols={['created_at', 'author', 'note']} />
      <Joined title="Adjustments" rows={byUid(adj.data?.rows)} cols={['created_at', 'actor', 'delta', 'reason']} />
    </div>
  )
}

function Joined({ title, rows, cols }: { title: string; rows: Row[]; cols: string[] }) {
  const shown = cols.filter((c) => rows.some((r) => c in r))
  return (
    <section>
      <h3 className="mb-3 panel-title">{title} ({rows.length})</h3>
      {rows.length === 0 ? <p className="text-xs text-navy-500">None.</p> : (
        <div className="panel overflow-x-auto">
          <table className="w-full text-left text-xs"><thead className="border-b border-line text-navy-500"><tr>{shown.map((c) => <th key={c} className="px-4 py-2 font-medium">{columnLabel(c)}</th>)}</tr></thead>
            <tbody>{rows.map((r, i) => <tr key={i} className="border-t border-line">{shown.map((c) => <td key={c} className="px-4 py-2 font-mono">{c === 'status' ? <StatusBadge status={String(r[c])} /> : cell(r[c], c)}</td>)}</tr>)}</tbody></table>
        </div>
      )}
    </section>
  )
}
