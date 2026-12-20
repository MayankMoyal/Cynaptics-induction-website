// Run via CHECK_CHROME=1 and test_ui.py against its isolated local API.
import {chromium} from 'playwright'
import assert from 'node:assert/strict'

const origin='http://127.0.0.1:'+Number(process.argv[2])
const browser=await chromium.launch({channel:'chrome'})
try {
 const page=await browser.newPage({viewport:{width:1440,height:900}})
 page.setDefaultTimeout(7000)
 const errors=[]
 page.on('pageerror',e=>errors.push(e.message))
 page.on('response',r=>{if(r.status()>=400)errors.push([r.status(),r.url()])})
 await page.goto(origin)
 await page.waitForFunction(()=>document.querySelector('.fact:last-child strong')?.textContent==='0')
 await page.evaluate(()=>document.fonts.ready)
 assert.equal((await page.request.get(origin+'/starter_kit.zip')).status(),200)
 const canvas=page.locator('canvas').first()
 await canvas.click({position:{x:55,y:100}})
 const frameTimes=await page.evaluate(async()=>{
   const ts=[]
   for(let i=0;i<61;i++)ts.push(await new Promise(requestAnimationFrame))
   return ts.slice(1).map((t,i)=>t-ts[i]).sort((a,b)=>a-b)
 })
 console.log('Hero frame intervals in ms, median and p95',frameTimes[30],frameTimes[56])
 async function checkWidths(){
  for(const width of [320,375,601,768,1081,1280,1440]){
   await page.setViewportSize({width,height:900})
   await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))))
   const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)
   if(overflow>1)errors.push([page.url(),width,overflow,await page.evaluate(()=>[...document.querySelectorAll('body *')].filter(el=>el.getBoundingClientRect().right>innerWidth+1).slice(0,3).map(el=>el.tagName+'.'+el.getAttribute('class')))])
  }
 }
 await checkWidths()
 for(const route of ['about','leaderboard','submit','home']){
  await page.locator('header nav a[href="#'+route+'"]').click()
  await page.locator('.view-'+(route==='submit'?'signin':route)).waitFor()
  await page.waitForFunction(()=>!document.documentElement.classList.contains('vt-axis'))
  await checkWidths()
 }
 await page.emulateMedia({reducedMotion:'reduce'})
 // Exercise larger totals without changing any competition records.
 await page.route('**/api/v1/competition/stats',route=>route.fulfill({json:{
  end:Math.floor(Date.now()/1000)+222*86400,ranked_students:8888,limit:3,hours:24,max_zip_mb:300
 }}))
 await page.reload()
 await page.waitForFunction(()=>document.querySelector('.fact:last-child strong')?.textContent==='8888')
 await checkWidths()
 await page.unroute('**/api/v1/competition/stats')
 for(const role of ['student','admin','owner']){
  await page.goto(origin+'/#signin')
  await page.locator('input[name=email]').fill(role+'@iiti.ac.in')
  await page.getByRole('button',{name:'Continue'}).click()
  if(role==='student')await page.locator('form.registration').waitFor()
  else {
   await page.waitForURL('**/admin.html#/admin')
   await page.waitForFunction(()=>document.body.textContent.includes('In queue')).catch(async e=>{
    console.error(errors,(await page.locator('body').innerText()).slice(0,500))
    throw e
   })
  }
  await checkWidths()
  if(role!=='student'){
   const mentorTile = page.locator('main a[href="#/admin/mentors"]')
   await mentorTile.getByText(/students without a mentor/).waitFor()
   await mentorTile.click()
   await page.getByText('Import from CSV', {exact:true}).waitFor()
   await page.goto(origin+'/admin.html#/admin/settings')
   await page.getByText('Maximum ZIP size (MB)',{exact:true}).waitFor()
   assert.equal(await page.getByText(/Training dataset ·/).count(),role==='owner'?1:0)
   for(const [key,value] of [['max_zip_mb','350'],['submission_window_hours','6'],['quota','4']]){
    const change=page.getByTestId('set-'+key)
    if(role==='admin'){assert.equal(await change.count(),0);continue}
    await change.click()
    const dialog=page.getByTestId('confirm-dialog')
    await dialog.locator('[name=value]').fill(value)
    assert.equal(await dialog.locator('[name=reason],[name=confirmation]').count(),0)
    assert.ok(!(await dialog.innerText()).includes('/admin/action/'))
    await dialog.getByRole('button',{name:'Confirm change'}).click()
    await dialog.waitFor({state:'hidden'})
    await change.locator('xpath=ancestor::tr').getByText(value,{exact:true}).waitFor()
   }
   if(role==='owner'){
    await page.goto(origin+'/')
    await page.waitForFunction(()=>document.querySelector('[data-stat=zip_size] strong')?.textContent==='350 MB')
    const stats=await (await page.request.get(origin+'/api/v1/competition/stats')).json()
    console.log('Saved settings',stats)
    assert.equal(stats.hours,6)
    assert.equal(stats.limit,4)
    await page.waitForFunction(()=>document.querySelector('[data-stat=attempts] strong')?.textContent==='4')
    assert.match(await page.locator('[data-stat=attempts]').innerText(),/6 hours/i)
   }
  }
  if(role==='admin'){
   const board=page.waitForResponse(r=>r.url().endsWith('/api/v1/leaderboard'))
   await page.goto(origin+'/#leaderboard')
   assert.equal((await board).status(),200)
   await page.locator('.view-leaderboard table').waitFor()
  }
  await page.getByRole('button',{name:'Sign out'}).first().click()
  await page.waitForFunction(()=>!sessionStorage.getItem('cynaptics-local-api'))
 }
 assert.deepEqual(errors,[])
 console.log('Chrome checks passed')
} finally {
 await browser.close()
}
