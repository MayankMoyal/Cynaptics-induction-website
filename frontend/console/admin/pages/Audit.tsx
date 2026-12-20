import { useState } from 'react'
import { Drawer } from '../../components/ui'
import { AdminTitle, SubNav } from '../AdminApp'
import { DataTable } from '../components/DataTable'
import { cell, type Row } from '../lib'

export default function Audit() {
  const [sel, setSel] = useState<Row | null>(null)
  return (
    <div>
      <SubNav group="settings" />
      <AdminTitle title="Audit log" />
      <DataTable section="audit" defaultColumns={['created_at', 'actor', 'action', 'target', 'reason']} onRowClick={setSel} />
      <Drawer open={!!sel} onClose={() => setSel(null)} title="Audit entry" wide>
        {sel && (
          <div className="space-y-4 text-sm">
            <dl className="grid grid-cols-[6rem_1fr] gap-1 font-mono text-xs">
              {['created_at', 'actor', 'action', 'target', 'reason'].map((k) => <div key={k} className="contents"><dt className="text-muted">{k}</dt><dd className="break-all">{cell(sel[k])}</dd></div>)}
            </dl>
            <JsonDiff before={parse(sel.before)} after={parse(sel.after)} />
          </div>
        )}
      </Drawer>
    </div>
  )
}

const parse = (v: unknown) => { if (typeof v === 'string') { try { return JSON.parse(v) } catch { return v } } return v }

/** Key-level before/after diff. */
export function JsonDiff({ before, after }: { before: unknown; after: unknown }) {
  const b = (before && typeof before === 'object' ? before : { value: before }) as Record<string, unknown>
  const a = (after && typeof after === 'object' ? after : { value: after }) as Record<string, unknown>
  const keys = [...new Set([...Object.keys(b), ...Object.keys(a)])].sort()
  return (
    <table className="w-full table-fixed text-left font-mono text-xs">
      <thead className="border-b border-line text-navy-500"><tr><th className="w-1/4 px-2 py-1">key</th><th className="px-2 py-1">before</th><th className="px-2 py-1">after</th></tr></thead>
      <tbody>
        {keys.map((k) => {
          const bs = JSON.stringify(b[k]), as = JSON.stringify(a[k])
          const changed = bs !== as
          return (
            <tr key={k} className="border-t border-line align-top">
              <td className="px-2 py-1">{k}</td>
              <td className={`break-all px-2 py-1 ${changed ? 'bg-coral/10 text-navy-500 line-through' : ''}`}>{bs ?? '—'}</td>
              <td className={`break-all px-2 py-1 ${changed ? 'bg-sky-100 font-medium text-navy-900' : ''}`}>{as ?? '—'}</td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}
