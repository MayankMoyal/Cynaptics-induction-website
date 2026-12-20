// Only run against the isolated demo Firebase portal.
import assert from 'node:assert/strict'
import { initializeApp, deleteApp } from 'firebase/app'
import { getAuth, connectAuthEmulator, GoogleAuthProvider, signInWithCredential,
  signInAnonymously, signOut } from 'firebase/auth'

const origin = 'http://127.0.0.1:8001'
for (const path of ['/', '/admin.html']) {
  const page = await (await fetch(origin + path)).text()
  assert.match(page, /name="firebase-test"/)
  assert.match(page, /demo-cynaptics/)
  assert.doesNotMatch(page, /name="local-testing"/)
}
const shortcut = await fetch(origin + '/local/login', {method:'POST'})
assert.ok([404,405].includes(shortcut.status))
const app = initializeApp({projectId:'demo-cynaptics', apiKey:'demo-key'})
const auth = getAuth(app)
connectAuthEmulator(auth, 'http://127.0.0.1:9099', {disableWarnings:true})

async function google(email) {
  const credential = GoogleAuthProvider.credential(JSON.stringify({sub:email,email,email_verified:true}))
  return (await signInWithCredential(auth, credential)).user.getIdToken()
}
async function check(token, path, status, method='GET', body) {
  const headers = {'Content-Type':'application/json'}
  if (token) headers.Authorization = 'Bearer ' + token
  const res = await fetch(origin+'/api/v1/'+path, {method,headers,body:JSON.stringify(body)})
  assert.equal(res.status,status,method+' '+path+' returned '+res.status+' expected '+status)
  if (status === 200) return res.json()
}
try {
  await check(null,'me',401)
  await check('invalid','me',401)
  await check(await (await signInAnonymously(auth)).user.getIdToken(),'me',403)
  for (const email of ['visitor@example.org','visitor@iiti.ac.in.example.org']) {
    await check(await google(email),'me',403)
  }
  console.log('PASS missing/invalid token, anonymous, outside and lookalike domains, disabled local login')
  const email = 'authcheck@iiti.ac.in'
  const student = await google(email)
  const admin = await google('admin@iiti.ac.in')
  const owner = await google('owner@iiti.ac.in')
  for (const [token,role] of [[student,'student'],[admin,'admin'],[owner,'super_admin']]) {
    assert.equal((await check(token,'me',200)).role,role)
    await check(token,'admin/overview',role==='student'?404:200)
    await check(token,'admin/admins',role==='super_admin'?200:404)
    console.log('PASS access for '+role)
  }
  const change = {email, confirmation:email, reason:'Firebase authorization test'}
  await check(admin,'admin/admins',403,'PUT',change)
  await check(owner,'admin/admins',200,'PUT',change)
  try {
    assert.equal((await check(student,'me',200)).role,'admin')
    await check(student,'admin/overview',200)
  } finally {
    await check(owner,'admin/admins',200,'DELETE',change)
  }
  assert.equal((await check(student,'me',200)).role,'student')
  await check(student,'admin/overview',404)
  await signOut(auth)
  assert.equal(auth.currentUser,null)
  console.log('PASS owner-only promotion, immediate demotion on unchanged token, SDK sign-out')
} finally {
  await deleteApp(app)
}
