import React,{useEffect,useState} from 'react'
import {base,local} from './account'
import {api} from './console/api'

export function useCompetitionStats(){
 const [stats,setStats]=useState(null)
 const [now,setNow]=useState(Date.now)
 useEffect(()=>{
  const controller = new AbortController()
  let timer,running=false
  async function refresh(){
   clearTimeout(timer)
   if(document.hidden||running||controller.signal.aborted)return
   running=true
   setNow(Date.now())
   const request=new AbortController()
   const cancel=()=>request.abort()
   controller.signal.addEventListener('abort',cancel)
   const timeout=setTimeout(cancel,8000)
   try{
    const response = await fetch(`${base}/api/v1/competition/stats`, {signal:request.signal,cache:"no-store"})
    if(response.ok){
     const data = await response.json()
     if(!controller.signal.aborted)setStats(data)
    }
   }catch{
    // Keep the last known totals while a later poll retries the connection.
   }finally{
    running=false
    clearTimeout(timeout)
    controller.signal.removeEventListener('abort',cancel)
    if(!controller.signal.aborted&&!document.hidden)timer=setTimeout(refresh,20000)
   }
  }
  document.addEventListener('visibilitychange',refresh)
  refresh()
  return ()=>{controller.abort();clearTimeout(timer);document.removeEventListener('visibilitychange',refresh)}
 },[])
 return {stats,now}
}

export function useCompetition(account,page,revision){
 const [snapshot,set]=useState(null)
 useEffect(()=>{
  if(!account)return
  const ctrl=new AbortController()
  const get=path=>api.get('/'+path,{signal:ctrl.signal})
  let timer,running=false,active=null
  const student=account.role==='student'
  const personal=student&&(page==='info'||page==='submit'||page==='signin')
  async function refresh(){
   clearTimeout(timer)
   if(document.hidden||running||ctrl.signal.aborted)return
   running=true
   let delay=personal?60000:20000
   try{
    if(active){
     const job=await get('me/status')
     if(ctrl.signal.aborted)return
     if(job&&job.id===active.id){
      delay=5000
      set(prev=>({...prev,job,history:prev.history.map(h=>h.id===job.id?{...h,status:job.status==='QUEUED'?'Queued':job.status.replaceAll('_',' ')}:h)}))
      return
     }
    }
    const [competition,quota,rows,job,history,announcements,notifications,results,me]=await Promise.all([
     get('competition'),student?get('quota'):null,get('leaderboard'),personal?get('me/status'):null,
     student&&(personal||local)?get('submissions'):[],student?get('announcements'):[],personal?get('notifications'):[],personal?get('results'):[],
     personal?get('me'):null
    ])
    const board=rows.map(r=>({name:r.display_name,score:100*r.score,f1:100*r.macro_f1,rank:r.rank,student:r.display_name===account.display_name}))
    const now=Date.now()/1000
    const paused=competition.paused||competition.maintenance||(competition.start>now)||(competition.end>0&&competition.end<=now)
    active=job
    if(job)delay=5000
    const entries=history.map(h=>({
     id:h.id,name:'Submission #'+h.id,start:h.created_at*1000,date:new Date(h.created_at*1000).toLocaleString(),
     status:h.status==='COMPLETED'?'Completed':h.status==='QUEUED'?'Queued':h.status.startsWith('FAILED')?'Failed':h.status.replaceAll('_',' '),
     score:h.public_score==null?null:h.public_score*100,f1:h.public_f1==null?null:(h.public_f1*100).toFixed(2),
     error:h.error_code,held:h.held
    }))
    if(!ctrl.signal.aborted)set({account,page,revision,competition,quota,board,job,history:entries,paused,announcements,notifications,results,mentor:me?me.mentor:account.mentor})
   }catch(e){
    active=null
    if(!ctrl.signal.aborted)set({account,page,revision,error:e.message})
    delay=10000
   }finally{
    running=false
    if(!ctrl.signal.aborted&&!document.hidden)timer=setTimeout(refresh,delay)
   }
  }
  document.addEventListener('visibilitychange',refresh)
  refresh()
  return ()=>{clearTimeout(timer);ctrl.abort();document.removeEventListener('visibilitychange',refresh)}
 },[account,page,revision])
 return snapshot?.account===account&&snapshot?.page===page&&snapshot?.revision===revision?snapshot:null
}

export function Registration({account,done}){
 const [error,setError]=useState(''),[busy,setBusy]=useState(false)
 async function submit(e){
  e.preventDefault()
  const data=Object.fromEntries(new FormData(e.currentTarget))
  setBusy(true)
  try{done(await api.patch('/me',data))}
  catch(e){setError(e.message)}finally{setBusy(false)}
 }
 return <form className="wrap page card registration" onSubmit={submit}>
  <h2>Complete your profile</h2><p>{account.email}</p>
  {['full_name','display_name','roll_number'].map((field,i)=><label key={field}>
   {['Full name','Leaderboard name','Roll number'][i]}
   <input name={field} required defaultValue={account[field]||''} minLength={i===2?3:2} maxLength={[100,40,32][i]}/>
  </label>)}
  {error&&<p role="alert">{error}</p>}<button className="btn" disabled={busy}>Save profile</button>
 </form>
}

export function Updates({db,reload}){
 const [error,set]=useState('')
 async function read(path){
  try{await api.post(path);reload()}catch(e){set(e.message)}
 }
 return <section className="wrap updates">
  {['announcements','notifications'].map(kind=>db[kind]?.map(item=><article className="card" key={kind+item.id}>
   <h3>{item.title}</h3><p>{item.body_md||item.body}</p>
   {!item.read_at&&<button className="link" onClick={()=>read('/'+kind+'/'+item.id+'/read')}>Mark as read</button>}
  </article>))}
  {db.results?.map(r=><article className="card" key={r.id}><h3>{r.name}</h3><p>{r.selected?'You are shortlisted.':'Published results'}</p><p>{r.message_md}</p><p>{r.names.join(', ')}</p></article>)}
  {error&&<p role="alert">{error}</p>}
 </section>
}

export function Report({id}){
 const [value,set]=useState(null)
 async function load(){
  try{
   const {report,private:final}=await api.get('/submissions/'+id+'/report')
   const format=r=>Object.entries(r).filter(([k,v])=>typeof v==='number').map(([k,v])=>k.replaceAll('_',' ')+ ' '+(v*100).toFixed(2)+'%').join(' · ')
   set('Public · '+format(report)+(final?' / Private · '+format(final):''))
  }catch(e){set(e.message)}
 }
 return value?<p>{value}</p>:<button className="link" onClick={load}>View report</button>
}
