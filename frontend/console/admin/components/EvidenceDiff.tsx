import { useMemo, useState } from 'react'

interface Evidence { id: number | string; files: Record<string, string> }

/** Side-by-side source comparison with submission + file pickers on each side. Lazy-loaded. */
export default function EvidenceDiff({ items }: { items: Evidence[] }) {
  const [l, setL] = useState(0)
  const [r, setR] = useState(Math.min(1, items.length - 1))
  const lFiles = Object.keys(items[l]?.files ?? {})
  const rFiles = Object.keys(items[r]?.files ?? {})
  const common = useMemo(() => lFiles.find((f) => rFiles.includes(f)) ?? lFiles[0] ?? '', [l, r]) // eslint-disable-line react-hooks/exhaustive-deps
  const [lf, setLf] = useState(common)
  const [rf, setRf] = useState(common)
  if (!items.length) return <p className="text-sm text-navy-500">No evidence files.</p>
  const picker = (idx: number, setIdx: (n: number) => void, file: string, setFile: (f: string) => void, files: string[], side: string) => (
    <div className="flex flex-wrap gap-2">
      <label className="text-xs text-navy-500">{side} submission
        <select className="field h-8 py-0 text-xs" value={idx} onChange={(e) => { const n = Number(e.target.value); setIdx(n); const fs = Object.keys(items[n].files); setFile(fs.includes(file) ? file : fs[0] ?? '') }}>
          {items.map((it, i) => <option key={String(it.id)} value={i}>#{String(it.id)}</option>)}
        </select>
      </label>
      <label className="min-w-0 flex-1 text-xs text-navy-500">{side} file
        <select className="field h-8 py-0 font-mono text-xs" value={file} onChange={(e) => setFile(e.target.value)}>
          {files.map((f) => <option key={f}>{f}</option>)}
        </select>
      </label>
    </div>
  )
  return (
    <div className="space-y-2">
      <div className="grid gap-2 md:grid-cols-2">
        {picker(l, setL, lf, setLf, lFiles, 'Left')}
        {picker(r, setR, rf, setRf, rFiles, 'Right')}
      </div>
      <div className="grid gap-2 md:grid-cols-2">
        {[items[l]?.files[lf],items[r]?.files[rf]].map((code,i)=>{const other=[items[r]?.files[rf],items[l]?.files[lf]][i]?.split("\n");return <pre key={i} className="max-h-[60vh] overflow-auto rounded-md border border-line bg-white p-4 font-mono text-xs leading-relaxed">{code?.split('\n').map((line,n)=><div key={n} className={line!==other?.[n]?'bg-sky-100':''}>{n+1}  {line}</div>)??'No retained files'}</pre>})}
      </div>
    </div>
  )
}
