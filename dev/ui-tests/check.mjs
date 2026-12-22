import { JSDOM } from 'jsdom'
import { readFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { setTimeout as sleep } from 'node:timers/promises'
const [port,role,dist='../frontend/dist']=process.argv.slice(2)
const origin='http://127.0.0.1:'+port
const network=globalThis.fetch
const admin=role!=='student'
const pair=admin?null:await (await network(origin+'/api/v1/sdk/start',{method:'POST'})).json()
const route=admin?'/admin.html#/admin':'/?sdk='+pair.code+'#info'
const html=await (await network(origin+route)).text()
const {window:w}=new JSDOM(html,{url:origin+route,pretendToBeVisual:true})
// Node imports chunks directly. Skip Vite's browser-only modulepreload polyfill.
w.DOMTokenList.prototype.supports=feature=>feature==='modulepreload'
for(const k of ['window','document','navigator','location','history','sessionStorage','localStorage','FormData','Element','HTMLElement','HTMLInputElement','Node','SVGElement','MutationObserver','Event','CustomEvent','FileReader'])
 Object.defineProperty(globalThis,k,{value:w[k],configurable:true,writable:true})
for(const k of ['getComputedStyle','addEventListener','removeEventListener','requestAnimationFrame','cancelAnimationFrame'])globalThis[k]=w[k].bind(w)
w.scrollTo=globalThis.scrollTo=()=>{}
globalThis.scrollY=0
globalThis.innerWidth=1280
globalThis.innerHeight=800
globalThis.FileReader=class{
 async readAsArrayBuffer(blob){this.result=await blob.arrayBuffer();this.onload({target:this})}
}
w.matchMedia=globalThis.matchMedia=()=>({matches:true,addListener(){},removeListener(){},addEventListener(){},removeEventListener(){}})
w.IntersectionObserver=globalThis.IntersectionObserver=w.ResizeObserver=globalThis.ResizeObserver=class{observe(){} unobserve(){} disconnect(){}}
const errors=[]
w.fetch=globalThis.fetch=async(path,options={})=>{
 let url=new URL(path,origin)
 // Vite preload links use the compiled module's file URL in Node.
 if(url.protocol==='file:'&&url.pathname.includes('/dist/assets/'))url=new URL('/assets/'+url.pathname.split('/').pop(),origin)
 if(url.origin!==origin)throw Error('Test only allows its own server')
 const r=await network(url,{...options,headers:{...options.headers,origin}})
 if(r.status>=400)errors.push([url.pathname,r.status])
 return r
}
if(admin){
 const result=await fetch('/local/login',{method:'POST',headers:{'X-Local-Login':'1','Content-Type':'application/json'},body:JSON.stringify({email:role+'@iiti.ac.in'})})
 sessionStorage.setItem('cynaptics-local-api',(await result.json()).token)
}
const entry=document.querySelector('script[type=module]').getAttribute('src')
await import(pathToFileURL(dist+entry))
const text=()=>document.body.textContent
const find=label=>[...document.querySelectorAll('button')].find(b=>b.textContent.trim()===label)
async function wait(check,label){
 for(let i=0;i<120;i++){if(check())return;await sleep(80)}
 throw Error(label+' '+text().slice(-580)+' '+JSON.stringify(errors))
}
if(!admin){
 await wait(()=>find('Continue'),'login')
 if(/owner|admin/i.test(text())||find('Student'))throw Error('Sign-in exposed roles')
 document.querySelector('[name=email]').value='student@iiti.ac.in'
 find('Continue').click()
 // A CLI approval link shows Authorize straight away; the terminal can finish the profile itself.
 await wait(()=>find('Authorize')&&text().includes(pair.code)&&!document.querySelector('form.registration'),'SDK approval before profile')
 find('Authorize').click()
 await wait(()=>text().includes('Approved. Return to your terminal.'),'SDK approved')
 const result=await fetch('/api/v1/sdk/exchange',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({secret:pair.device})})
 if(!(await result.json()).secret) throw Error('SDK approval missing')
 // Without the approval link the portal still asks for the profile before anything else.
 location.hash='submit'
 await wait(()=>document.querySelector('form.registration'),'registration')
 if(document.querySelector('[name=branch],[name=year]'))throw Error('Unexpected profile fields')
 for(const [name,value] of Object.entries({full_name:'Local Tester',display_name:'Local Tester',roll_number:'TEST001'}))document.querySelector('[name='+name+']').value=value
 find('Save profile').click()
 await wait(()=>!document.querySelector('form.registration'),'profile saved')
 location.hash='info'
 await wait(()=>text().includes('Your mentor')&&text().includes('Mentors are being assigned'),'mentor placeholder')
 const staff=(await (await fetch('/local/login',{method:'POST',headers:{'X-Local-Login':'1','Content-Type':'application/json'},body:JSON.stringify({email:'admin@iiti.ac.in'})})).json()).token
 const mentors='roll_number,mentor_name,mentor_phone,mentor_email\nTEST001,Asha Rao,98765 43210,asha@iiti.ac.in\n'
 const imported=await fetch('/api/v1/admin/mentors/import',{method:'POST',headers:{Authorization:'Bearer '+staff,'Content-Type':'application/json'},body:JSON.stringify({csv:mentors,reason:'UI mentor check'})})
 if(!imported.ok)throw Error('Mentor import failed')
 await wait(()=>find('Hide sample data')&&text().includes('resnet_v3.zip')&&text().includes('91.24%'),'sample history')
 location.hash='leaderboard'
 await wait(()=>document.querySelector('tr.you')?.textContent.includes('Local Tester')&&document.querySelectorAll('tbody tr').length===12,'sample leaderboard')
 find('Hide sample data').click()
 location.hash='info'
 await wait(()=>text().includes('No submissions yet'),'empty history')
 await wait(()=>text().includes('Asha Rao')&&document.querySelector('.mentor a[href="https://wa.me/919876543210"]')&&document.querySelector('.mentor a[href="mailto:asha@iiti.ac.in"]'),'assigned mentor')
 console.log('Mentor card on My info passed')
 location.hash='submit'
 await wait(()=>find('Submit ZIP'),'submit')
 const input=document.querySelector('input[type=file]')
 const zip=readFileSync('example-submission.zip')
 const file=new File([zip],'example.zip')
 Object.defineProperty(input,'files',{value:[file]})
 input.dispatchEvent(new Event('change',{bubbles:true}))
 await wait(()=>!find('Submit ZIP').disabled,'selected')
 find('Submit ZIP').click()
 await wait(()=>text().includes('Completed'),'score')
 find('View report').click()
 await wait(()=>text().includes('macro f1'),'report')
 location.hash='leaderboard'
 await wait(()=>document.querySelector('tr.you')?.textContent.includes('Local Tester'),'ranking')
 find('Sign out').click()
 await wait(()=>!sessionStorage.getItem('cynaptics-local-api'),'sign out')
}else{
 await wait(()=>text().includes('In queue'),'overview')
 for(const path of ['users','mentors','submissions','queue','cases','announcements','shortlists','settings','audit','system','admins']){
  location.hash='/admin/'+path
  await sleep(450)
  if(path==='mentors')await wait(()=>text().includes('Import from CSV')&&text().includes('Without a mentor'),'mentors page')
  if(path==='settings'){
   await wait(()=>text().includes('Maximum ZIP size (MB)'),'settings')
   const change=document.querySelector('[data-testid="set-max_zip_mb"]')
   if(role==='admin'&&change)throw Error('Admin can edit ZIP size')
   if(role==='owner'){
    change.click()
    await wait(()=>find('Confirm change'),'setting dialog')
    const dialog=document.querySelector('[data-testid="confirm-dialog"]')
    if(dialog.querySelector('[name=reason],[name=confirmation]')||dialog.textContent.includes('/admin/action/'))throw Error('Extra setting fields')
    const input=dialog.querySelector('[name=value]')
    const enter=async value=>{
     Object.getOwnPropertyDescriptor(w.HTMLInputElement.prototype,'value').set.call(input,value)
     input.dispatchEvent(new Event('input',{bubbles:true}))
     await sleep(50)
    }
    await enter('0')
    if(!find('Confirm change').disabled)throw Error('Invalid limit enabled')
    await enter('350')
    find('Confirm change').click()
    await wait(()=>!find('Confirm change')&&change.closest('tr').cells[1].textContent==='350','saved ZIP setting')
    console.log('Owner single-confirm ZIP setting passed')
    const schedule=document.querySelector('[data-testid="set-leaderboard_opens"]')
    schedule.click()
    await wait(()=>find('Confirm change'),'leaderboard dialog')
    const days=document.querySelector('[data-testid="confirm-dialog"] [name=value]')
    Object.getOwnPropertyDescriptor(w.HTMLInputElement.prototype,'value').set.call(days,'3')
    days.dispatchEvent(new Event('input',{bubbles:true}))
    await sleep(50)
    find('Confirm change').click()
    await wait(()=>!find('Confirm change')&&schedule.closest('tr').cells[1].textContent.includes('(in 3 days)'),'scheduled leaderboard')
    const shown=document.querySelector('[data-testid="set-leaderboard"]').closest('tr').cells[1]
    await wait(()=>shown.textContent==='Off','leaderboard off')
    document.querySelector('[data-testid="set-leaderboard"]').click()
    await wait(()=>find('Confirm change'),'leaderboard switch dialog')
    // The on/off choice defaults to on.
    find('Confirm change').click()
    await wait(()=>!find('Confirm change')&&shown.textContent==='On'&&schedule.closest('tr').cells[1].textContent==='Not scheduled','leaderboard back on')
    console.log('Owner leaderboard schedule passed')
   }
  }
  if(/super[ _]admin/i.test(text())||(role==='admin'&&/owner|admin access/i.test(text())))throw Error('Unexpected role label on '+path)
  if(!document.body.textContent.trim()||text().includes('Something went wrong'))throw Error('Invalid page '+path)
 }
 await wait(()=>text().includes(role==='owner'?'Primary owner':'In queue'),'admin access')
 if(role==='owner'&&!document.querySelector('[data-testid="access-role"]'))throw Error('Primary owner cannot grant Owner')
 if(role==='admin'&&location.hash!=='#/admin')throw Error('Admin route protection failed')
 if(!!find('Add')!==(role==='owner'))throw Error('Admin role controls '+text().slice(-350))
}
if(errors.length)throw Error(JSON.stringify(errors))
console.log(role+' React/API test passed')
process.exit(0)
