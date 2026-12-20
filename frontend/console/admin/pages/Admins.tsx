import { useQuery } from '@tanstack/react-query'
import { Lock, Plus } from 'lucide-react'
import { useState } from 'react'
import { api, ApiError } from '../../api'
import { useMe } from '../../auth/AuthProvider'
import { Button, ErrorPanel, Spinner } from '../../components/ui'
import { AdminTitle, SubNav } from '../AdminApp'
import { useConfirm } from '../components/Confirm'

interface AdminsResp { locked: string; admins: string[] }

export default function Admins() {
  const me = useMe()
  const confirm = useConfirm()
  const q = useQuery<AdminsResp, ApiError>({ queryKey: ['admin', 'admins'], queryFn: () => api.get('/admin/admins'), retry: false })
  const [email, setEmail] = useState('')
  const isOwner = me.role === 'super_admin'
  const readOnly = !isOwner || (q.error instanceof ApiError && q.error.status === 403)

  const change = (method: 'PUT' | 'DELETE', target: string) => confirm({
    section: 'admins', target, action: method === 'PUT' ? 'add' : 'remove', title: method === 'PUT' ? `Add admin ${target}` : `Remove admin ${target}`, danger: method === 'DELETE',
    send: (b) => (method === 'PUT' ? api.put('/admin/admins', { email: target, reason: b.reason, confirmation: b.confirmation }) : api.del('/admin/admins', { email: target, reason: b.reason, confirmation: b.confirmation })),
    onDone: () => { setEmail(''); q.refetch() },
  })

  return (
    <div className="max-w-2xl">
      <SubNav group="settings" />
      <AdminTitle title="Admin management" sub={readOnly ? 'Read-only: only the owner can add or remove admins.' : 'Owner only.'} />
      {q.isPending ? <Spinner /> : q.error && q.error.status !== 403 ? <ErrorPanel error={q.error} onRetry={() => q.refetch()} /> : q.error ? (
        <p className="panel p-5 text-sm" data-testid="admins-readonly">{q.error.message}</p>
      ) : (
        <div className="space-y-4">
          <ul className="divide-y divide-line panel">
            <li className="flex items-center gap-2 px-4 py-3 font-mono text-sm"><Lock className="h-4 w-4" aria-label="Owner, locked" /> {q.data.locked} <span className="ml-auto text-xs text-muted">Owner</span></li>
            {q.data.admins.filter((a) => a !== q.data.locked).map((a) => (
              <li key={a} className="flex items-center gap-2 px-4 py-3 font-mono text-sm">{a}
                {!readOnly && <button onClick={() => change('DELETE', a)} className="ml-auto inline-flex h-8 items-center rounded-token border border-coral/60 px-3 text-xs font-medium text-navy-900 hover:bg-coral/10">Remove</button>}
              </li>
            ))}
          </ul>
          {!readOnly && (
            <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (/^[^@\s]+@[^@\s]+$/.test(email.trim())) change('PUT', email.trim()) }}>
              <label className="flex-1"><span className="sr-only">Admin email</span><input className="field" type="email" placeholder="new.admin@iiti.ac.in" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
              <Button type="submit" disabled={!/^[^@\s]+@[^@\s]+$/.test(email.trim())}><Plus className="h-4 w-4" aria-hidden /> Add</Button>
            </form>
          )}
        </div>
      )}
    </div>
  )
}
