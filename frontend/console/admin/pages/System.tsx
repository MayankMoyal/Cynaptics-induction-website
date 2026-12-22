import { AdminTitle } from '../AdminApp'
import { cell, columnLabel, useAdminData } from '../lib'
import { ErrorPanel, Spinner } from '../../components/ui'

export default function System() {
  const q = useAdminData('system')
  const rows = q.data?.rows ?? []
  return (
    <div>
      <AdminTitle title="System" sub="Backups, evaluation data and internal versions, straight from the server." />
      {q.isPending ? <Spinner /> : q.error ? <ErrorPanel error={q.error} /> : (
        <div className="overflow-hidden panel">
          <table className="w-full text-left text-sm">
            <tbody>{rows.map((r, i) => <tr key={i} className="border-t border-line first:border-0"><td className="w-1/3 px-5 py-3 font-medium text-navy-900">{columnLabel(String(r.key))}</td><td className="break-all px-5 py-3 font-mono text-xs text-navy-900">{cell(r.value, String(r.key))}</td></tr>)}</tbody>
          </table>
        </div>
      )}
    </div>
  )
}
