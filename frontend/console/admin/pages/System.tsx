import { AdminTitle, SubNav } from '../AdminApp'
import { cell, useAdminData } from '../lib'
import { ErrorPanel, Spinner } from '../../components/ui'

export default function System() {
  const q = useAdminData('system')
  const rows = q.data?.rows ?? []
  const backup = rows.find((r) => /backup/i.test(String(r.key ?? r.name)))
  return (
    <div>
      <SubNav group="settings" />
      <AdminTitle title="System" sub={backup ? `Last backup: ${cell(backup.value)}` : undefined} />
      {q.isPending ? <Spinner /> : q.error ? <ErrorPanel error={q.error} /> : (
        <div className="overflow-hidden panel">
          <table className="w-full text-left text-sm">
            <tbody>{rows.map((r, i) => <tr key={i} className="border-t border-line first:border-0"><td className="w-1/3 px-3 py-2 font-mono text-xs text-muted">{cell(r.key ?? r.name)}</td><td className="break-all px-3 py-2 font-mono text-xs">{cell(r.value)}</td></tr>)}</tbody>
          </table>
        </div>
      )}
    </div>
  )
}
