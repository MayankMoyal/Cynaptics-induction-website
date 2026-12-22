import { useQuery } from '@tanstack/react-query'
import { Crown, Lock, Plus, ShieldCheck } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { api, ApiError } from '../../api'
import { useMe } from '../../auth/AuthProvider'
import { Button, ErrorPanel, Spinner } from '../../components/ui'
import { AdminTitle } from '../AdminApp'
import { useConfirm } from '../components/Confirm'

type Access = 'admin' | 'owner'
interface AdminsResp { locked: string; admins: string[]; owners: string[]; manage_owners: boolean }

const EMAIL = /^[^@\s]+@[^@\s]+$/

export default function Admins() {
  const me = useMe()
  const confirm = useConfirm()
  const q = useQuery<AdminsResp, ApiError>({ queryKey: ['admin', 'admins'], queryFn: () => api.get('/admin/admins'), retry: false })
  const [email, setEmail] = useState('')
  const [access, setAccess] = useState<Access>('admin')
  const canEdit = me.role === 'super_admin' && !q.error
  const manageOwners = !!q.data?.manage_owners

  const change = (target: string, role: Access | 'remove', current?: Access) => {
    const remove = role === 'remove'
    const title = remove ? `Remove ${current === 'owner' ? 'Owner' : 'admin'} access for ${target}`
      : current ? `Make ${target} ${role === 'owner' ? 'an Owner' : 'an admin'}` : `Add ${target} as ${role === 'owner' ? 'Owner' : 'admin'}`
    const body = (b: { reason: string; confirmation: string }) => ({ email: target, reason: b.reason, confirmation: b.confirmation, role: remove ? 'admin' : role })
    confirm({
      section: 'admins', target, action: remove ? 'remove' : 'add', title, danger: remove || role === 'owner',
      description: role === 'owner' ? 'Owners can change every setting, manage admins and see all records.' : undefined,
      send: (b) => (remove ? api.del('/admin/admins', body(b)) : api.put('/admin/admins', body(b))),
      onDone: () => { setEmail(''); setAccess('admin'); q.refetch() },
    })
  }

  const person = (icon: ReactNode, address: string, role: string, buttons?: ReactNode) => (
    <li key={address} className="flex min-h-16 flex-wrap items-center gap-3 px-5 py-3 text-sm" data-testid={`access-${address}`}>
      {icon}
      <div className="min-w-0 flex-1 basis-48"><div className="break-all font-medium text-navy-900">{address}</div><div className="text-xs text-navy-500">{role}</div></div>
      {buttons && <div className="flex gap-2">{buttons}</div>}
    </li>
  )
  const row = (address: string, current: Access) => {
    const other = canEdit && address !== me.email
    return person(current === 'owner' ? <Crown className="h-4 w-4" aria-hidden /> : <ShieldCheck className="h-4 w-4" aria-hidden />, address, current === 'owner' ? 'Owner' : 'Admin',
      other && (current === 'admin' || manageOwners) && <>
        {manageOwners && <button className="btn-sm" onClick={() => change(address, current === 'owner' ? 'admin' : 'owner', current)}>{current === 'owner' ? 'Make admin' : 'Make owner'}</button>}
        <button className="btn-sm danger" onClick={() => change(address, 'remove', current)}>Remove</button>
      </>)
  }

  return (
    <div className="max-w-2xl">
      <AdminTitle title="Admin access" sub={manageOwners ? 'You are the primary owner. You can add admins and other owners.' : 'Owners add and remove admins. Only the primary owner grants Owner.'} />
      {q.isPending ? <Spinner /> : q.error && q.error.status !== 403 ? <ErrorPanel error={q.error} onRetry={() => q.refetch()} /> : q.error ? (
        <p className="panel p-5 text-sm" data-testid="admins-readonly">{q.error.message}</p>
      ) : (
        <div className="space-y-4">
          <ul className="panel divide-y divide-line">
            {person(<Lock className="h-4 w-4" aria-hidden />, q.data.locked, 'Primary owner · set on the server')}
            {q.data.owners.map((o) => row(o, 'owner'))}
            {q.data.admins.map((a) => row(a, 'admin'))}
          </ul>
          {canEdit && (
            <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); if (EMAIL.test(email.trim())) change(email.trim().toLowerCase(), access) }}>
              <label className="min-w-0 flex-1 basis-full sm:basis-0"><span className="sr-only">Email</span><input className="field" type="email" placeholder="name@iiti.ac.in" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
              {manageOwners && (
                <label><span className="sr-only">Access</span>
                  <select className="field" value={access} onChange={(e) => setAccess(e.target.value as Access)} data-testid="access-role">
                    <option value="admin">Admin</option><option value="owner">Owner</option>
                  </select>
                </label>
              )}
              <Button type="submit" disabled={!EMAIL.test(email.trim())}><Plus className="h-4 w-4" aria-hidden /> Add</Button>
            </form>
          )}
        </div>
      )}
    </div>
  )
}
