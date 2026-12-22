import {createRoot} from 'react-dom/client'
import {HashRouter} from 'react-router-dom'
import {QueryClient,QueryClientProvider} from '@tanstack/react-query'
import {LazyMotion,domMax,MotionConfig} from 'framer-motion'
import {Identity,roleLabel} from './auth/AuthProvider'
import {Toaster} from './components/toast'
import {restore,logout,local} from '../account'
import AdminApp from './admin/AdminApp'
import {setUnauthorizedHandler} from './api'
import './styles.css'
const root=createRoot(document.getElementById('root')!)
const client=new QueryClient({defaultOptions:{queries:{retry:false}}})
function deny(){
 client.clear()
 root.render(<main className="mx-auto max-w-2xl p-6"><div className="panel mt-10 p-5"><h1 className="panel-title">This page is for organisers</h1><p className="mt-2 text-sm text-navy-500">Sign in with an account that has admin access. <a href="./#signin" className="font-medium underline">Go to sign in</a></p></div></main>)
}
async function start(){
 const me=await restore()
 if(!me||!['admin','super_admin'].includes(me.role))return deny()
 setUnauthorizedHandler(deny)
 root.render(<Identity.Provider value={me}><QueryClientProvider client={client}><LazyMotion features={domMax}><MotionConfig reducedMotion="user"><HashRouter>
 <div className="notice">{local?'Local test · ':''}{me.email} · {roleLabel(me.role)}
 <button onClick={async()=>{await logout();location.replace('./')}}>Sign out</button></div>
 <AdminApp/><Toaster/>
 </HashRouter></MotionConfig></LazyMotion></QueryClientProvider></Identity.Provider>)
}
start().catch(deny)
