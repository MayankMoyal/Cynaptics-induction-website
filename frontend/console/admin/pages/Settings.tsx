import { useCompetition } from '../../lib/queries'
import { useMe } from '../../auth/AuthProvider'
import { cell, useAdminData } from '../lib'
import { AdminTitle } from '../AdminApp'
import { useConfirm, type ValueSpec } from '../components/Confirm'
import { fmtUntil, nowS } from '../../lib/format'
import Datasets from './Datasets'

interface KeyDef { key: string; label: string; value: ValueSpec; help?: string; ownerOnly?: boolean }
const KEYS: KeyDef[] = [
  { key: 'start', label: 'Start', value: { kind: 'datetime', label: 'Start (local time)' } },
  { key: 'end', label: 'End', value: { kind: 'datetime', label: 'End (local time)' } },
  { key: 'freeze', label: 'Freeze leaderboard at', value: { kind: 'datetime', label: 'Freeze (local time)' } },
  { key: 'leaderboard', label: 'Show leaderboard to students', ownerOnly: true, value: { kind: 'bool' }, help: 'Off hides rankings on the portal and in the CLI. Admins still see them.' },
  { key: 'leaderboard_opens', label: 'Open leaderboard after (days)', ownerOnly: true, value: { kind: 'number', label: 'Days from now, 0 cancels', min: 0, max: 365 }, help: 'Hides the leaderboard now and opens it by itself after this many days.' },
  { key: 'quota', label: 'Submissions per student', ownerOnly: true, value: { kind: 'number', label: 'Attempts per window', min: 0 }, help: 'Extra attempts granted to individual students still apply.' },
  { key: 'submission_window_hours', label: 'Rolling window (hours)', ownerOnly: true, value: { kind: 'number', label: 'Hours', min: 1 }, help: 'Existing submissions within the new window count immediately.' },
  { key: 'max_zip_mb', label: 'Maximum ZIP size (MB)', ownerOnly: true, value: { kind: 'number', label: 'MB including trained weights', min: 1 }, help: 'Applies to new and unfinished uploads.' },
  { key: 'pause', label: 'Pause submissions', value: { kind: 'bool' } },
  { key: 'pause_queue', label: 'Pause queue', value: { kind: 'bool' } },
  { key: 'maintenance', label: 'Maintenance mode', value: { kind: 'bool' } },
  { key: 'reveal', label: 'Reveal private results', value: { kind: 'bool' }, help: 'Only after the competition has ended.' },
  { key: 'backup', label: 'Run backup', value: { kind: 'bool' } },
  { key: 'rescore', label: 'Rescore with new ground truth', value: { kind: 'text', label: 'Ground-truth SHA-256', pattern: /^[0-9a-f]{64}$/i, patternMessage: '64 hex characters.' } },
  { key: 'scan', label: 'Integrity scan', value: { kind: 'text', label: '"all" or a submission id', pattern: /^(all|\d+)$/, patternMessage: 'Type all or a submission id.' } },
]

export default function Settings() {
  const confirm = useConfirm()
  const owner = useMe().role === 'super_admin'
  const comp = useCompetition()
  const data = useAdminData('settings')
  const values = new Map((data.data?.rows ?? []).map((r) => [String(r.key ?? r.name), r.value]))
  function display(k:KeyDef){
    const board=comp.data?.leaderboard
    if(k.key==='leaderboard')return board ? (board.open ? 'On' : 'Off') : '—'
    if(k.key==='leaderboard_opens'){
      if(!board?.opens_at)return 'Not scheduled'
      return `${cell(board.opens_at,'opens_at')} (in ${fmtUntil(board.opens_at)})`
    }
    const effective=comp.data?.[k.key as keyof typeof comp.data]
    const val=k.ownerOnly ? effective ?? values.get(k.key) : values.get(k.key) ?? effective
    if(k.value.kind==='datetime')return Number(val)?cell(val,'set_at'):'Not set'
    if(k.value.kind==='bool')return Number(val)?'On':'Off'
    if(val==null||val==='')return '—'
    return cell(val)
  }
  const ended = comp.data ? comp.data.end>0 && nowS() >= comp.data.end : false
  return (
    <div>
      <AdminTitle title="Settings" sub="Competition dates, limits and the leaderboard. Every change is recorded in the audit log." />
      {owner && <Datasets/>}
      <div className="panel overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-line text-xs text-navy-500"><tr><th className="w-1/2 px-5 py-3 font-medium">Setting</th><th className="px-5 py-3 font-medium">Current</th><th className="px-5 py-3"><span className="sr-only">Action</span></th></tr></thead>
          <tbody>
            {KEYS.map((k) => {
              const disabled = k.key === 'reveal' && !ended
              const value = k.key==='max_zip_mb' ? {...k.value,max:comp.data?.max_unzipped_mb} : k.value
              return (
                <tr key={k.key} className="border-t border-line">
                  <td className="px-5 py-3"><div className="font-medium text-navy-900">{k.label}</div>{k.help && <div className="text-xs text-navy-500">{k.help}</div>}</td>
                  <td className="px-5 py-3 font-mono text-xs text-navy-900">{display(k)}</td>
                  <td className="px-5 py-3 text-right">{k.key==="freeze"&&Number(values.get(k.key))>0&&<button className="btn-sm mr-2" onClick={()=>confirm({section:"settings",target:"freeze",action:"set",title:"Unfreeze leaderboard",value:{kind:"number",min:0,max:0,label:"Enter 0 to clear the freeze"}})}>Unfreeze</button>}
                    {k.ownerOnly && !owner ? <span className="text-xs text-navy-500">Read only</span> :
                    <button disabled={disabled} title={disabled ? 'Available once the competition has ended' : undefined}
                      onClick={() => confirm({ section: 'settings', target: k.key, action: 'set', title: k.label, value, description: k.ownerOnly ? `Current value ${display(k)}. ${k.help} ${value.max ? 'Maximum '+value.max+' MB.' : ''}` : undefined, danger: ['reveal', 'rescore', 'end'].includes(k.key) })}
                      className="btn-sm" data-testid={`set-${k.key}`}>
                      Change
                    </button>}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
