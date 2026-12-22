import React,{useEffect,useRef,useState} from 'react'
import {api,API_BASE} from './console/api'
import {fmtDateTime} from './console/lib/format'
import {Prompt} from './Hero'

/** `cynaptics login` opens ?sdk=CODE&cli=PORT&state=STATE. The grant only ever goes to 127.0.0.1. */
export function cliLogin(){
 const q=new URLSearchParams(location.search)
 const port=Number(q.get('cli')),state=q.get('state')||''
 return q.get('sdk')&&Number.isInteger(port)&&port>=1024&&port<=65535&&/^[\w-]{16,64}$/.test(state)?{port,state}:null
}

/** Shown on My info only while a terminal or notebook is asking to sign in. */
export function CliApproval({account,onDone}){
 const [code,setCode]=useState(()=>new URLSearchParams(location.search).get('sdk'))
 const [message,setMessage]=useState('')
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
 async function decide(approve){
  setBusy(true)
  setMessage('')
  try{
   await api.post('/sdk/approve',{code,approve})
   history.replaceState(null,'',location.pathname+'#info')
   setCode(null)
   setMessage(approve?'Approved. Return to your terminal.':'Sign-in denied.')
   onDone()
  }catch(e){setMessage(e.message)}finally{setBusy(false)}
 }
 if(!code&&!message)return null
 return <section className="card cli-approval">
 {code&&cli&&<><h3>Signing you in to the Cynaptics CLI…</h3><p className="muted">{account.email}</p></>}
 {code&&!cli&&<><h3>Authorize the Cynaptics CLI</h3>
 <p>{account.email} · Approve only if you started this request and the code matches your terminal or notebook.</p>
 {/* Mono, not the pixel face: 0/O, 5/S and 8/B must be easy to tell apart. */}
 <strong className="cli-code">{code}</strong>
 <p>Lets the Cynaptics CLI do everything you can do here: submit, see results and rankings, and download data.</p>
 <div className="actions"><button className="btn" disabled={busy} onClick={()=>decide(true)}>Authorize</button>
 <button className="btn ghost" disabled={busy} onClick={()=>decide(false)}>Deny</button></div></>}
 {message&&<p role="status">{message}</p>}
 </section>
}

/** Terminals and notebooks signed in with this account. */
export function CliSessions(){
 const [sessions,setSessions]=useState([])
 const [message,setMessage]=useState('')
 const [busy,setBusy]=useState(false)
 const refresh=async()=>setSessions(await api.get('/sdk/sessions'))
 useEffect(()=>{refresh().catch(e=>setMessage(e.message))},[])
 async function act(action){
  setBusy(true)
  setMessage('')
  try{await action();await refresh()}catch(e){setMessage(e.message)}
  finally{setBusy(false)}
 }
 async function copy(){
  if(!navigator.clipboard)throw Error('Use an HTTPS connection to copy secrets.')
  const {secret}=await api.post('/sdk/colab')
  try{
   await navigator.clipboard.writeText(new URL(API_BASE,location.origin).origin+'|'+secret)
  }catch{throw Error('Clipboard unavailable. Revoke the new session below.')}
  setMessage('Copied. In Colab Secrets, add CYNAPTICS_SESSION and allow access only for your trusted notebook. Clear your clipboard afterward.')
 }
 return <section className="cli-sessions"><Prompt>cynaptics sessions</Prompt><h3>CLI sessions</h3>
 <div className="card">
 {sessions.length?<ul>{sessions.map(s=><li key={s.id}><span><b>{s.label}</b> · {fmtDateTime(s.created)}</span><button className="btn ghost small-btn" disabled={busy} onClick={()=>act(()=>api.del('/sdk/sessions/'+s.id))}>Revoke</button></li>)}</ul>
  :<p className="muted">No terminal is signed in. Install the CLI from the <a className="link" href="#about">Guide</a>.</p>}
 <div className="colab"><p className="muted">For Google Colab, create a secret that keeps notebooks signed in. Keep it out of notebook cells.</p>
 <button className="btn ghost small-btn" disabled={busy} onClick={()=>act(copy)}>Create and copy Colab secret</button></div>
 {message&&<p role="status">{message}</p>}
 </div></section>
}
