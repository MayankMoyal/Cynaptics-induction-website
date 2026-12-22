import { useEffect, useState } from 'react'
import { api } from '../../api'
import { Button, ErrorPanel, Field, Tag } from '../../components/ui'
import { useConfirm } from '../components/Confirm'

type Release = { version: string; sha256: string; size: number }
type Data = { active: string; versions: Release[] }

/** Training data releases, owners only. */
export default function Datasets() {
  const confirm = useConfirm()
  const [data, setData] = useState<Data>({ active: '', versions: [] })
  const [version, setVersion] = useState('')
  const [sha, setSha] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState<unknown>(null)
  const refresh = async () => setData(await api.get<Data>('/admin/datasets'))
  useEffect(() => { refresh().catch(setError) }, [])

  const release = (v: string, hash: string) => confirm({
    section: 'datasets', target: v || 'downloads', action: v ? 'publish' : 'disable', quick: true, danger: !v,
    title: v ? `Publish training dataset ${v}` : 'Disable training downloads',
    description: v ? 'Students can download this version straight away.' : 'New downloads stop. Links already issued work for up to 30 minutes.',
    send: async () => { await api.post('/admin/datasets', { version: v, sha256: hash }); await refresh() },
    onDone: () => { setMessage(v ? `Published ${v}` : 'Downloads disabled'); setVersion(''); setSha('') },
  })

  return (
    <section className="panel mb-4 p-5 text-sm">
      <h2 className="panel-title">Training dataset · {data.active || 'Downloads disabled'}</h2>
      <p className="mt-1 text-navy-500">Upload training/{version || 'v1'}.zip to Cloudflare R2 first. Use a new version for each change.</p>
      <form className="mt-4 grid items-end gap-3 sm:grid-cols-[10rem_1fr_auto]" onSubmit={(e) => { e.preventDefault(); release(version, sha) }}>
        <Field label="Version">{(id) => <input id={id} className="field" required placeholder="v1" value={version} onChange={(e) => setVersion(e.target.value.trim())} />}</Field>
        <Field label="ZIP SHA-256">{(id) => <input id={id} className="field font-mono" required pattern="[a-fA-F0-9]{64}" placeholder="64 hex characters" value={sha} onChange={(e) => setSha(e.target.value.trim())} />}</Field>
        <div className="flex gap-2"><Button type="submit">Publish</Button>{data.active && <Button type="button" variant="outline" onClick={() => release('', '')}>Disable downloads</Button>}</div>
      </form>
      {message && <p role="status" className="mt-3 text-navy-700">{message}</p>}
      {error != null && <div className="mt-3"><ErrorPanel error={error} onRetry={() => { setError(null); refresh().catch(setError) }} /></div>}
      {data.versions.length > 0 && (
        <ul className="mt-4 divide-y divide-line border-t border-line">
          {data.versions.map((r) => (
            <li key={r.version} className="flex min-h-12 items-center gap-3"><span className="font-medium text-navy-900">{r.version}</span><span className="text-navy-500">{(r.size / 1048576).toFixed(1)} MB</span>
              <span className="ml-auto">{r.version === data.active ? <Tag tone="lime">Active</Tag> : <button type="button" className="btn-sm" onClick={() => release(r.version, r.sha256)}>Activate</button>}</span></li>
          ))}
        </ul>
      )}
    </section>
  )
}
