const env=import.meta.env
const testing=['localhost','127.0.0.1'].includes(location.hostname)&&document.querySelector('meta[name="firebase-test"]')
const settings=testing?JSON.parse(testing.content):null
export const emulator=settings?.emulator===true
const config=settings?.web??{apiKey:env.VITE_FIREBASE_API_KEY,projectId:env.VITE_FIREBASE_PROJECT_ID,appId:env.VITE_FIREBASE_APP_ID,authDomain:env.VITE_FIREBASE_AUTH_DOMAIN}
export const configured=Object.values(config).every(Boolean)
export const local=!!document.querySelector('meta[name="local-testing"]')&&['localhost','127.0.0.1'].includes(location.hostname)
export const base=testing||local?'':(env.VITE_API_BASE_URL||'').trim().replace(/(?:\/api\/v1)?\/?$/,'')
const localKey='cynaptics-local-api'
let sdk
async function client(){
 if(!configured)throw Error('Institute sign-in is not configured.')
 return sdk??=Promise.all([import('firebase/app'),import('firebase/auth')]).then(([app,auth])=>{
 const service=auth.getAuth(app.initializeApp(config))
 if(emulator){
  if(!config.projectId.startsWith('demo-'))throw Error('Expected a demo project.')
  auth.connectAuthEmulator(service,'http://127.0.0.1:9099')
 }
 return {service,auth}
 })
}
export async function profile(user){
 const token=await user.getIdToken()
 const response=await fetch((local?'':base)+'/api/v1/me',{headers:{Authorization:'Bearer '+token},cache:'no-store'})
 if(!response.ok)throw Error(response.status===403?'Use a verified IIT Indore Google account with access to the competition.':'Could not verify your account. Please try again.')
 const data=await response.json()
 if(!['student','admin','super_admin'].includes(data.role))throw Error('Your account could not be verified.')
 return data
}
export async function restore(){
 if(local){
  if(!sessionStorage.getItem(localKey))return null
  try{return await profile({getIdToken:adminToken})}
  catch(e){sessionStorage.removeItem(localKey);throw e}
 }
 if(!configured)return null
 const {service}=await client()
 await service.authStateReady()
 return service.currentUser?profile(service.currentUser):null
}
export async function login(email){
 if(local){
  const r=await fetch('/local/login',{method:'POST',headers:{'X-Local-Login':'1','Content-Type':'application/json'},body:JSON.stringify({email})})
  if(!r.ok)throw Error('Use a valid local test email.')
  sessionStorage.setItem(localKey,(await r.json()).token)
  return restore()
 }
 const {service,auth}=await client()
 const provider=new auth.GoogleAuthProvider()
 provider.setCustomParameters({hd:'iiti.ac.in',prompt:'select_account'})
 const result=await auth.signInWithPopup(service,provider)
 try{return await profile(result.user)}catch(e){await auth.signOut(service);throw e}
}
export async function logout(){
 if(local){sessionStorage.removeItem(localKey);return}
 const {service,auth}=await client()
 await auth.signOut(service)
}
export async function adminToken(){
 if(local)return sessionStorage.getItem(localKey)
 const {service}=await client()
 if(!service.currentUser)throw Error('Sign in required')
 return service.currentUser.getIdToken()
}
