import {roleLabel} from '../../auth/AuthProvider'
import { Lock } from 'lucide-react'
import { useState } from 'react'
import { Drawer } from '../../components/ui'
import { USER_ACTIONS } from '../actions'
import { AdminTitle } from '../AdminApp'
import { useConfirm } from '../components/Confirm'
import { ActionMenu, DataTable } from '../components/DataTable'
import { cell, useAdminData, type Row } from '../lib'
import { MentorForm } from './Mentors'

export const isProtected = (r: Row) => r.role === 'super_admin'

export default function Users() {
  const [open, setOpen] = useState<Row | null>(null)
  return (
    <div>
      <AdminTitle title="Students" sub="Students register with their institute account." />
      <DataTable section="users" defaultColumns={['uid', 'email', 'display_name', 'full_name', 'roll_number', 'status', 'role']} onRowClick={setOpen}
        actions={(r) => isProtected(r) ? <span className="inline-flex items-center gap-1 text-xs text-navy-500"><Lock className="h-3 w-3" aria-hidden /> protected</span> : <div className="flex gap-2"><UserActions uid={String(r.uid)} /></div>} />
      <Drawer open={!!open} onClose={() => setOpen(null)} title={open ? `User ${cell(open.display_name)}` : 'User'} wide>
        {open && <Profile u={open} />}
      </Drawer>
    </div>
  )
}

export function UserActions({ uid, caseId, only }: { uid: string; caseId?: string | number; only?: typeof USER_ACTIONS }) {
  const confirm = useConfirm()
  return <ActionMenu items={(only ?? USER_ACTIONS).map((a) => ({ label: a.label, danger: a.danger, onClick: () => confirm({ section: 'users', target: uid, action: a.action, title: `${a.label} user`, value: a.value, danger: a.danger, caseId }) }))} />
}

function Profile({ u }: { u: Row }) {
  const uid = String(u.uid)
  const subs = useAdminData('submissions', uid)
  const notes = useAdminData('notes', uid)
  const adj = useAdminData('adjustments', uid)
  const byUid = (rows?: Row[]) => (rows ?? []).filter((r) => String(r.uid ?? r.user_id ?? r.target) === uid)
  return (
    <div className="space-y-6 text-sm">
      <dl className="grid grid-cols-[8rem_1fr] gap-x-3 gap-y-1">
        {Object.entries(u).map(([k, v]) => <div key={k} className="contents"><dt className="font-mono text-xs text-muted">{k}</dt><dd className="break-all font-mono text-xs">{k==='role'?roleLabel(v):cell(v)}</dd></div>)}
      </dl>
      {!isProtected(u) && u.role === 'student' && <MentorForm uid={uid} />}
      {isProtected(u) ? <p className="flex items-center gap-2 rounded-md border border-line bg-white p-3"><Lock className="h-4 w-4" aria-hidden /> Owner account: protected, no actions</p> : <UserActions uid={uid} />}
      <Joined title="Submissions" rows={byUid(subs.data?.rows)} cols={['id', 'status', 'public_score', 'held', 'refunded', 'created_at']} />
      <Joined title="Notes" rows={byUid(notes.data?.rows)} cols={['created_at', 'actor', 'text', 'note', 'body']} />
      <Joined title="Adjustments" rows={byUid(adj.data?.rows)} cols={['created_at', 'actor', 'kind', 'amount', 'value', 'reason']} />
    </div>
  )
}

function Joined({ title, rows, cols }: { title: string; rows: Row[]; cols: string[] }) {
  const shown = cols.filter((c) => rows.some((r) => c in r))
  return (
    <section>
      <h3 className="mb-3 panel-title">{title} ({rows.length})</h3>
      {rows.length === 0 ? <p className="text-xs text-muted">None.</p> : (
        <div className="overflow-x-auto rounded-md border border-line bg-white">
          <table className="w-full text-left text-xs"><thead className="border-b border-line text-navy-500"><tr>{shown.map((c) => <th key={c} className="px-2 py-1 font-mono">{c}</th>)}</tr></thead>
            <tbody>{rows.map((r, i) => <tr key={i} className="border-t border-line">{shown.map((c) => <td key={c} className="px-2 py-1 font-mono">{cell(r[c])}</td>)}</tr>)}</tbody></table>
        </div>
      )}
    </section>
  )
}
