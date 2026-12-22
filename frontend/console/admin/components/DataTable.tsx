import { ChevronDown, ChevronLeft, ChevronRight, Columns3, Download, Search } from 'lucide-react'
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { ErrorPanel, Sev, Spinner, StatusBadge, cx } from '../../components/ui'
import { toast } from '../../components/toast'
import { errorMessage } from '../../api'
import { cell, columnLabel, exportCsv, PAGE_SIZE, useAdminData, type Row } from '../lib'

interface Props {
  section: string
  /** Columns shown by default; others can be added with the picker. */
  defaultColumns?: string[]
  initialQuery?: string
  onRowClick?: (r: Row) => void
  actions?: (r: Row) => ReactNode
  sort?: (a: Row, b: Row) => number
  filter?: (r: Row) => boolean
  toolbar?: ReactNode
  placeholder?: string
}

/** One reusable admin table: server search across all columns, 200-row pages, column picker, CSV export. */
export function DataTable({ section, defaultColumns, initialQuery = '', onRowClick, actions, sort, filter, toolbar, placeholder }: Props) {
  const [input, setInput] = useState(initialQuery)
  const [q, setQ] = useState(initialQuery)
  const [offset, setOffset] = useState(0)
  const [picker, setPicker] = useState(false)
  useEffect(() => { setInput(initialQuery); setQ(initialQuery); setOffset(0) }, [initialQuery])
  useEffect(() => { const t = setTimeout(() => { setQ(input); setOffset(0) }, 300); return () => clearTimeout(t) }, [input])
  const data = useAdminData(section, q, offset)

  const rows = useMemo(() => {
    let r = data.data?.rows ?? []
    if (filter) r = r.filter(filter)
    if (sort) r = [...r].sort(sort)
    return r
  }, [data.data, filter, sort])
  const allCols = useMemo(() => {
    const s = new Set<string>()
    for (const r of (data.data?.rows ?? []).slice(0, 50)) Object.keys(r).forEach((k) => s.add(k))
    return [...s]
  }, [data.data])
  const storageKey = `cyn.admin.cols.${section}`
  const [cols, setCols] = useState<string[] | null>(() => { try { return JSON.parse(localStorage.getItem(storageKey) || 'null') } catch { return null } })
  const shown = (cols ?? defaultColumns ?? allCols.slice(0, 8)).filter((c) => allCols.length === 0 || allCols.includes(c))
  const toggle = (c: string) => {
    const next = shown.includes(c) ? shown.filter((x) => x !== c) : [...shown, c]
    setCols(next); localStorage.setItem(storageKey, JSON.stringify(next))
  }
  const total = data.data?.total
  const hasNext = total != null ? offset + PAGE_SIZE < total : (data.data?.rows.length ?? 0) >= PAGE_SIZE

  return (
    <div className="panel" data-testid={`table-${section}`}>
      <div className="flex flex-wrap items-center gap-2 border-b border-line p-4">
        <label className="relative min-w-56 flex-1">
          <span className="sr-only">Search {section}</span>
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-navy-500" aria-hidden />
          <input className="field h-9 min-h-9 py-1 pl-8 text-sm" placeholder={placeholder || `Search ${section}`} value={input} onChange={(e) => setInput(e.target.value)} />
        </label>
        {toolbar}
        <div className="relative">
          <button onClick={() => setPicker((p) => !p)} className="btn-quiet" aria-expanded={picker}><Columns3 className="h-4 w-4" aria-hidden /> Columns</button>
          {picker && (
            <div className="absolute right-0 z-20 mt-1 max-h-72 w-56 overflow-y-auto rounded-md border border-line bg-white p-2 shadow-[0_16px_32px_-16px_#111a2e40]">
              {allCols.map((c) => (
                <label key={c} className="flex items-center gap-2 rounded px-2 py-1 text-sm hover:bg-paper">
                  <input type="checkbox" checked={shown.includes(c)} onChange={() => toggle(c)} /> {columnLabel(c)}
                </label>
              ))}
            </div>
          )}
        </div>
        <button onClick={() => exportCsv(section, q).catch((e) => toast(errorMessage(e), 'error'))} className="btn-quiet"><Download className="h-4 w-4" aria-hidden /> CSV</button>
      </div>
      {data.error ? <div className="p-3"><ErrorPanel error={data.error} onRetry={() => data.refetch()} /></div> : (
        <div className="relative overflow-x-auto">
          <table className="w-full text-left text-[13px]">
            <thead className="border-b border-line text-navy-500">
              <tr>{shown.map((c) => <th key={c} className="whitespace-nowrap px-4 py-3 font-medium">{columnLabel(c)}</th>)}{actions && <th className="sticky right-0 bg-white px-4 py-3"><span className="sr-only">Actions</span></th>}</tr>
            </thead>
            <tbody>
              {data.isPending && <tr><td className="p-4" colSpan={shown.length + 1}><Spinner /></td></tr>}
              {!data.isPending && rows.length === 0 && <tr><td className="p-8 text-center text-navy-500" colSpan={shown.length + 1}>No rows</td></tr>}
              {rows.map((r, i) => (
                <tr key={String(r.id ?? r.uid ?? i)} onClick={onRowClick ? () => onRowClick(r) : undefined}
                  className={cx('group border-t border-line align-middle transition-colors first:border-t-0', (onRowClick || actions) && 'hover:bg-paper', onRowClick && 'cursor-pointer')}>
                  {shown.map((c) => <td key={c} className="h-11 max-w-[22rem] truncate px-4 font-mono text-[12px] text-navy-900" title={cell(r[c], c)}><Value k={c} v={r[c]} /></td>)}
                  {actions && <td className="sticky right-0 whitespace-nowrap bg-white px-4 py-2 text-right transition-colors group-hover:bg-paper shadow-[-12px_0_12px_-12px_#111a2e29]" onClick={(e) => e.stopPropagation()}>{actions(r)}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="flex items-center justify-between border-t border-line px-4 py-3 text-xs text-navy-500">
        <span>{rows.length ? `${offset + 1}–${offset + (data.data?.rows.length ?? 0)}` : '0'}{total != null && ` of ${total}`}{data.isFetching && ' · refreshing'}</span>
        <div className="flex gap-1">
          <button disabled={offset === 0} onClick={() => setOffset((o) => Math.max(0, o - PAGE_SIZE))} className="rounded-token border border-line bg-white p-1.5 hover:bg-paper disabled:opacity-40" aria-label="Previous page"><ChevronLeft className="h-4 w-4" /></button>
          <button disabled={!hasNext} onClick={() => setOffset((o) => o + PAGE_SIZE)} className="rounded-token border border-line bg-white p-1.5 hover:bg-paper disabled:opacity-40" aria-label="Next page"><ChevronRight className="h-4 w-4" /></button>
        </div>
      </div>
    </div>
  )
}

/** Statuses, severities and levels are tags in every table; everything else is text. */
export function Value({ k, v }: { k: string; v: unknown }) {
  if (typeof v === 'string' && v) {
    if (k === 'severity') return <Sev s={v} />
    if (k === 'status' || k === 'level') return <StatusBadge status={v} />
  }
  return <>{cell(v, k)}</>
}

/** Row actions. One or two are buttons; more collapse into one menu, unless `inline` lays them out on the page. */
export function ActionMenu({ items, inline }: { inline?: boolean; items: { label: string; onClick: () => void; danger?: boolean; disabled?: boolean }[] }) {
  const [pos, setPos] = useState<{ top: number; right: number } | null>(null)
  useEffect(() => {
    if (!pos) return
    const close = () => setPos(null)
    const key = (e: KeyboardEvent) => e.key === 'Escape' && close()
    window.addEventListener('scroll', close, true); window.addEventListener('resize', close); window.addEventListener('keydown', key)
    return () => { window.removeEventListener('scroll', close, true); window.removeEventListener('resize', close); window.removeEventListener('keydown', key) }
  }, [pos])
  if (inline || items.length <= 2) return (
    <div className="inline-flex flex-wrap justify-end gap-1">
      {items.map((it) => <button key={it.label} disabled={it.disabled} onClick={it.onClick} className={cx('btn-sm', it.danger && 'danger')}>{it.label}</button>)}
    </div>
  )
  /* The menu is drawn on the page body, so neither the table's scroll box nor the sticky column can cover it. */
  const height = items.length * 32 + 8
  return (
    <>
      <button aria-haspopup="menu" aria-expanded={!!pos} className="btn-sm"
        onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); const below = r.bottom + 4 + height < innerHeight; setPos(pos ? null : { top: below ? r.bottom + 4 : Math.max(8, r.top - 4 - height), right: innerWidth - r.right }) }}>
        Actions <ChevronDown className="h-3.5 w-3.5" aria-hidden />
      </button>
      {pos && createPortal(<>
        <div className="fixed inset-0 z-40" onClick={() => setPos(null)} />
        <div role="menu" style={{ top: pos.top, right: pos.right }} className="fixed z-50 w-48 rounded-md border border-line bg-white p-1 text-left shadow-[0_16px_32px_-16px_#111a2e40]">
          {items.map((it, i) => <button role="menuitem" key={it.label} disabled={it.disabled} onClick={() => { setPos(null); it.onClick() }}
            className={cx('flex h-8 w-full items-center rounded-token px-3 text-sm transition-colors hover:bg-paper disabled:opacity-40', it.danger ? 'text-navy-900 hover:bg-coral/10' : 'text-ink', it.danger && !items[i - 1]?.danger && i > 0 && 'mt-1 border-t border-line pt-1')}>{it.label}</button>)}
        </div>
      </>, document.body)}
    </>
  )
}
