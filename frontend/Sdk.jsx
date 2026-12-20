import React,{useEffect,useRef,useState} from 'react'
import {api,API_BASE} from './console/api'

/** `cynaptics login` opens ?sdk=CODE&cli=PORT&state=STATE. The grant only ever goes to 127.0.0.1. */
export function cliLogin(){
 const q=new URLSearchParams(location.search)
 const port=Number(q.get('cli')),state=q.get('state')||''
 return q.get('sdk')&&Number.isInteger(port)&&port>=1024&&port<=65535&&/^[\w-]{16,64}$/.test(state)?{port,state}:null
}

export function Sdk({account}){
 const [code,setCode]=useState(()=>new URLSearchParams(location.search).get('sdk'))
 const [message,setMessage]=useState('')
 const [sessions,setSessions]=useState([])
 const [busy,setBusy]=useState(false)
 const [cli]=useState(cliLogin)
 const started=useRef(false)
 useEffect(()=>{
  // Signing in is the approval, like logging in to the website: no code to compare or button to press.
  if(!cli||!code||started.current)return
  started.current=true
  api.post('/sdk/approve',{code,approve:true,loopback:true}).then(({grant})=>{
   history.replaceState(null,'',location.pathname+'#info')
   setCode(null)
   setMessage('Signed in. Returning to your terminal…')
   location.replace(`http://127.0.0.1:${cli.port}/callback?state=${encodeURIComponent(cli.state)}&grant=${encodeURIComponent(grant)}`)
  }).catch(e=>{setCode(null);setMessage(e.message+' Run cynaptics login again in your terminal.')})
 },[])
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
  setMessage(approve?'Approved. Return to your terminal.':'Sign-in denied.')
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
 {code&&cli&&<div role="status"><h3>Signing you in to the Cynaptics CLI…</h3><p>{account.email}</p></div>}
 {code&&!cli&&<div><h3>Authorize the Cynaptics CLI</h3>
 <p>{account.email} · Approve only if you started this request and the code matches your terminal or notebook.</p>
 <strong className="pixel">{code}</strong>
 <p>Lets the Cynaptics CLI do everything you can do here: submit, see results and rankings, and download data.</p>
 <button className="btn" disabled={busy} onClick={()=>act(()=>decide(true))}>Authorize</button>
 <button className="btn" disabled={busy} onClick={()=>act(()=>decide(false))}>Deny</button></div>}
 <p role="status">{message}</p>
 <details><summary>SDK sessions</summary>
 {sessions.map(s=><p key={s.id}>{s.label} · {new Date(s.created*1000).toLocaleString()} <button className="btn small-btn" disabled={busy} onClick={()=>act(()=>api.del('/sdk/sessions/'+s.id))}>Revoke</button></p>)}
 <p>Optional persistent access for Google Colab. Keep the secret out of notebook cells.</p>
 <button className="btn small-btn" disabled={busy} onClick={()=>act(copy)}>Create and copy Colab secret</button>
 </details></section>
}
