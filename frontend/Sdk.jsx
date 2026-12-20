import React,{useEffect,useState} from 'react'
import {api,API_BASE} from './console/api'

export function Sdk({account}){
 const [code,setCode]=useState(()=>new URLSearchParams(location.search).get('sdk'))
 const [message,setMessage]=useState('')
 const [sessions,setSessions]=useState([])
 const [busy,setBusy]=useState(false)
 async function refresh(){setSessions(await api.get('/sdk/sessions'))}
 useEffect(()=>{refresh().catch(e=>setMessage(e.message))},[])
 async function act(action){
  setBusy(true)
  setMessage('')
  try{await action();await refresh()}catch(e){setMessage(e.message)}
  finally{setBusy(false)}
 }
 async function decide(approve){
  await api.post('/sdk/approve',{code,approve})
  history.replaceState(null,'',location.pathname+'#info')
  setCode(null)
  setMessage(approve?'Approved. Return to your SDK.':'Sign-in denied.')
 }
 async function copy(){
  if(!navigator.clipboard)throw Error('Use an HTTPS connection to copy secrets.')
  const {secret}=await api.post('/sdk/colab')
  try{
   await navigator.clipboard.writeText(new URL(API_BASE,location.origin).origin+'|'+secret)
  }catch{throw Error('Clipboard unavailable. Revoke the new session below.')}
  setMessage('Copied. In Colab Secrets, add CYNAPTICS_SESSION and allow access only for your trusted notebook. Clear your clipboard afterward.')
 }
 return <section className="card sdk-panel">
 {code&&<div><h3>Authorize SDK access</h3>
 <p>{account.email} · Approve only if you started this request and the code matches your terminal or notebook.</p>
 <strong className="pixel">{code}</strong>
 <p>Allows dataset downloads, submissions and access to your results and rankings.</p>
 <button className="btn" disabled={busy} onClick={()=>act(()=>decide(true))}>Authorize</button>
 <button className="btn" disabled={busy} onClick={()=>act(()=>decide(false))}>Deny</button></div>}
 <p role="status">{message}</p>
 <details><summary>SDK sessions</summary>
 {sessions.map(s=><p key={s.id}>{s.label} · {new Date(s.created*1000).toLocaleString()} <button className="btn small-btn" disabled={busy} onClick={()=>act(()=>api.del('/sdk/sessions/'+s.id))}>Revoke</button></p>)}
 <p>Optional persistent access for Google Colab. Keep the secret out of notebook cells.</p>
 <button className="btn small-btn" disabled={busy} onClick={()=>act(copy)}>Create and copy Colab secret</button>
 </details></section>
}
