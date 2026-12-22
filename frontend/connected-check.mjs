import assert from 'node:assert/strict'
import {createInterface} from 'node:readline'
import {chromium} from 'playwright'

const [, , url, checksum]=process.argv
const origin=new URL(url).origin
assert.equal(origin,'http://127.0.0.1:8001')
const browser=await chromium.launch({channel:'chrome'})
const input=createInterface({input:process.stdin})
const line=new Promise(resolve=>input.once('line',resolve))
const errors=[]
async function signIn(path,email){
 const page=await browser.newPage({reducedMotion:'reduce'})
 page.setDefaultTimeout(14000)
 page.on('pageerror',e=>errors.push(e.message))
 page.on('response',r=>{if(r.url().startsWith(origin+'/api/')&&r.status()>=400)errors.push([r.status(),new URL(r.url()).pathname])})
 await page.goto(path)
 const popup=page.waitForEvent('popup')
 await page.getByRole('button',{name:'Continue with Google'}).click()
 const google=await popup
 await google.waitForURL('http://127.0.0.1:9099/**')
 await google.getByText(email,{exact:true}).first().click()
 return page
}
try {
 const page=await signIn(url,'authcheck@iiti.ac.in')
 for(const [key,value] of Object.entries({full_name:'Pilot Student',display_name:'SDK Pilot',roll_number:'PILOT001'}))
  await page.locator('input[name='+key+']').fill(value)
 await page.getByRole('button',{name:'Save profile'}).click()
 await page.getByText(new URL(url).searchParams.get('sdk'),{exact:true}).waitFor()
 await page.getByRole('button',{name:'Authorize',exact:true}).click()
 await page.getByText('Approved. Return to your terminal.').waitFor()
 console.log('approved')
 const owner=await signIn(origin+'/#signin','owner@iiti.ac.in')
 await owner.waitForURL('**/admin.html#/admin')
 await owner.goto(origin+'/admin.html#/admin/settings')
 await owner.getByLabel('Version',{exact:true}).fill('pilot')
 await owner.getByLabel('ZIP SHA-256').fill(checksum)
 await owner.getByRole('button',{name:'Publish',exact:true}).click()
 await owner.getByTestId('confirm-dialog').getByRole('button',{name:'Confirm publish'}).click()
 await owner.getByText('Published pilot',{exact:true}).waitFor()
 console.log('published')
 await owner.close()
 await page.bringToFront()
 await page.goto(origin+'/#submit')
 await page.locator('input[type=file]').setInputFiles('example-submission.zip')
 await page.getByRole('button',{name:'Submit ZIP'}).click()
 await page.locator('.history summary').getByText('Submission #1',{exact:true}).waitFor()
 console.log('uploaded')
 const {scores,me}=JSON.parse(await line)
 await page.reload()
 for(const [i,score] of scores.entries()){
  const row=page.locator('.history summary').filter({hasText:'Submission #'+(i+1)})
  await row.getByText('Completed',{exact:true}).waitFor()
  assert.equal(await row.locator('b').innerText(),(100*score).toFixed(2)+'%')
 }
 await page.goto(origin+'/#leaderboard')
 const row=page.locator('tr.you')
 assert.equal(Number(await row.locator('.rank').innerText()),me.rank)
 assert.equal(await row.locator('.strong').innerText(),(100*me.published_score).toFixed(2)+'%')
 await page.goto(origin+'/#submit')
 assert.equal(Number(await page.locator('.quota .pixel').innerText()),me.quota.remaining)
 await page.goto(origin+'/#info')
 const revoke=page.getByRole('button',{name:'Revoke',exact:true})
 await revoke.click()
 await revoke.waitFor({state:'detached'})
 assert.deepEqual(errors,[])
 console.log('revoked')
} finally {
 if(errors.length)console.error(errors)
 input.close()
 await browser.close()
}
