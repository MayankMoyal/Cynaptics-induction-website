import {useEffect,useState} from 'react'
import {api,errorMessage} from '../../api'

type Release={version:string;sha256:string;size:number}
type Data={active:string;versions:Release[]}

export default function Datasets(){
 const [data,setData]=useState<Data>({active:'',versions:[]})
 const [version,setVersion]=useState('')
 const [sha,setSha]=useState('')
 const [busy,setBusy]=useState(false)
 const [message,setMessage]=useState('')
 async function refresh(){setData(await api.get<Data>('/admin/datasets'))}
 useEffect(()=>{refresh().catch(e=>setMessage(errorMessage(e)))},[])
 async function publish(v:string,hash:string){
  if(!window.confirm(v?'Publish training dataset '+v+'?':'Disable new training downloads?'))return
  setBusy(true)
  try{
   await api.post('/admin/datasets',{version:v,sha256:hash})
   await refresh()
   setMessage(v?'Published '+v:'Downloads disabled')
  }catch(e){setMessage(errorMessage(e))}finally{setBusy(false)}
 }
 const button="rounded-md bg-navy-900 text-white px-4 py-2 disabled:opacity-50"
 return <section className="rounded-md border border-line bg-white p-5 mb-5 text-sm">
 <h2 className="font-semibold">Training dataset · {data.active||'Downloads disabled'}</h2>
 <p className="my-3">Upload training/{version||'v1'}.zip in Cloudflare R2 first. Use a new version for each change.</p>
 <form className="flex flex-wrap gap-2" onSubmit={e=>{e.preventDefault();publish(version,sha)}}>
 <input className="rounded-md border border-line p-2" required aria-label="Version" placeholder="Version" value={version} onChange={e=>setVersion(e.target.value.trim())}/>
 <input className="rounded-md border border-line p-2 grow" required pattern="[a-fA-F0-9]{64}" placeholder="ZIP SHA-256" aria-label="ZIP SHA-256" value={sha} onChange={e=>setSha(e.target.value.trim())}/>
 <button className={button} disabled={busy}>Publish</button>
 {data.active&&<button type="button" className={button} disabled={busy} onClick={()=>publish('','')}>Disable downloads</button>}
 </form>
 <p role="status">{message}</p>
 {data.versions.map(r=><p key={r.version} className="mt-3">{r.version} · {(r.size/1048576).toFixed(1)} MB {r.version===data.active?' · Active':<button className={button} disabled={busy} onClick={()=>publish(r.version,r.sha256)}>Activate</button>}</p>)}
 </section>
}
