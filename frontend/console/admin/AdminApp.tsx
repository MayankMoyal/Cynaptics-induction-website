import { ArrowLeft, ListOrdered, ClipboardList, ShieldCheck, History, Activity, Bell, Gauge, Inbox, Settings, ShieldAlert, Users, UserCheck } from 'lucide-react'
import { lazy, Suspense } from 'react'
import { m } from 'framer-motion'
import { NavLink, Navigate, Route, Routes, Link, useLocation } from 'react-router-dom'
import { useMe } from '../auth/AuthProvider'
import { Logo } from '../components/Logo'
import { Spinner, cx } from '../components/ui'
import { ConfirmProvider } from './components/Confirm'
const Overview = lazy(() => import('./pages/Overview'))

const UsersPage = lazy(() => import('./pages/Users'))
const MentorsPage = lazy(() => import('./pages/Mentors'))
const SubmissionsPage = lazy(() => import('./pages/Submissions'))
const QueuePage = lazy(() => import('./pages/Queue'))
const CasesPage = lazy(() => import('./pages/Cases'))
const CasePage = lazy(() => import('./pages/CaseDetail'))
const AnnouncementsPage = lazy(() => import('./pages/Announcements'))
const ShortlistsPage = lazy(() => import('./pages/Shortlists'))
const SettingsPage = lazy(() => import('./pages/Settings'))
const AuditPage = lazy(() => import('./pages/Audit'))
const SystemPage = lazy(() => import('./pages/System'))
const AdminsPage = lazy(() => import('./pages/Admins'))

/** Kept short: Queue lives under Submissions; System and Admins live under Settings. */
const NAV = [
  { to: '/admin', label: 'Overview', icon: Gauge, match: ['/admin'] },
  { to: '/admin/users', label: 'Students', icon: Users, match: ['/admin/users'] },
  { to: '/admin/mentors', label: 'Mentors', icon: UserCheck, match: ['/admin/mentors'] },
  { to: '/admin/submissions', label: 'Submissions', icon: Inbox, match: ['/admin/submissions'] },
  { to: '/admin/queue', label: 'Queue', icon: ListOrdered, match:['/admin/queue'] },
  { to: '/admin/cases', label: 'Integrity', icon: ShieldAlert, match: ['/admin/cases'] },
  { to: '/admin/announcements', label: 'Announcements', icon: Bell, match: ['/admin/announcements'] },
  { to:'/admin/shortlists',label:'Shortlists',icon:ClipboardList,match:['/admin/shortlists'] },
  { to:'/admin/settings',label:'Settings',icon:Settings,match:['/admin/settings'] },
  { to:'/admin/audit',label:'Audit log',icon:History,match:['/admin/audit'] },
  { to:'/admin/system',label:'System',icon:Activity,match:['/admin/system'] },
  { to:'/admin/admins',label:'Admin access',icon:ShieldCheck,match:['/admin/admins'] },
]

/** Sub-pages shown as tabs at the top of a section. */
export const SUBNAV: Record<string, { to: string; label: string }[]> = {
  submissions: [{ to: '/admin/submissions', label: 'Submissions' }, { to: '/admin/queue', label: 'Queue' }],
  comms: [{ to: '/admin/announcements', label: 'Announcements' }, { to: '/admin/shortlists', label: 'Shortlists' }],
  settings: [{ to: '/admin/settings', label: 'Competition' }, { to: '/admin/audit', label: 'Audit log' }, { to: '/admin/system', label: 'System' }, { to: '/admin/admins', label: 'Admins' }],
}

export function SubNav({ group }: { group: keyof typeof SUBNAV }) {
  const owner=useMe().role==="super_admin"
  return (
    <nav aria-label="Section" className="mb-4 flex gap-1 border-b border-line md:hidden">
      {SUBNAV[group].filter(t=>owner||t.label!=="Admins").map((t) => (
        <NavLink key={t.to} to={t.to} end
          className={({ isActive }) => cx('-mb-px border-b-2 px-3 py-2 text-sm font-medium no-underline hover:no-underline', isActive ? 'border-navy-900 text-navy-900' : 'border-transparent text-navy-500 hover:text-navy-900')}>
          {t.label}
        </NavLink>
      ))}
    </nav>
  )
}

export default function AdminApp() {
  const me = useMe()
  const { pathname } = useLocation()
  const isOn = (match: string[]) => match.some((m) => (m === '/admin' ? pathname === '/admin' : pathname.startsWith(m)))
  return (
    <div className="admin flex min-h-[calc(100dvh-40px)] flex-col md:flex-row">
      <aside className="flex flex-col bg-navy-900 text-white md:sticky md:top-10 md:h-[calc(100dvh-40px)] md:w-64 md:shrink-0 md:overflow-y-auto">
        <div className="flex items-center justify-between gap-3 p-4 md:px-4 md:pb-6 md:pt-5"><Logo /><span className="hidden font-mono text-xs text-navy-300 md:inline">console</span></div>
        <p className="hidden px-6 pb-2 text-xs font-medium text-navy-300 md:block">Competition</p>
        <nav aria-label="Admin" className="flex gap-0.5 overflow-x-auto px-3 pb-3 md:flex-1 md:flex-col md:overflow-auto">
          {NAV.filter(item=>item.label!=="Admin access"||me.role==="super_admin").map(({ to, label, icon: Icon, match }) => (
            <NavLink key={to} to={to}
              className={() => cx('relative flex h-9 items-center gap-3 whitespace-nowrap rounded-token px-3 text-sm font-medium no-underline transition-colors hover:no-underline', isOn(match) ? 'text-white' : 'text-navy-300 hover:bg-navy-800/60 hover:text-white')}>
              {isOn(match) && <m.span layoutId="side-ink" className="absolute inset-0 rounded-token bg-navy-800 shadow-[inset_2px_0_0_var(--color-sky-500)]" transition={{ type: 'spring', stiffness: 520, damping: 36 }} />}
              <Icon className={cx("relative h-4 w-4", isOn(match) ? "text-sky-500" : "")} strokeWidth={1.5} aria-hidden /> <span className="relative">{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="hidden border-t border-navy-700 p-5 text-xs text-navy-300 md:block">
          <div className="truncate font-mono text-white">{me.email}</div>
          <div className="mt-1">{me.role === 'super_admin' ? 'Owner' : 'Admin'}</div>
          <a href="./" className="mt-4 inline-flex items-center gap-2 font-medium !text-sky-500"><ArrowLeft className="h-3.5 w-3.5" aria-hidden /> Student portal</a>
        </div>
      </aside>
      <main className="min-w-0 flex-1 px-4 py-6 md:px-8 md:py-8" id="main">
        <ConfirmProvider>
          <Suspense fallback={<Spinner />}>
            <m.div key={pathname} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.32, ease: [0.2, 0, 0, 1] }}>
            <Routes>
              <Route path="/admin" element={<Overview />} />
              <Route path="/admin/users" element={<UsersPage />} />
              <Route path="/admin/mentors" element={<MentorsPage />} />
              <Route path="/admin/submissions" element={<SubmissionsPage />} />
              <Route path="/admin/queue" element={<QueuePage />} />
              <Route path="/admin/cases" element={<CasesPage />} />
              <Route path="/admin/cases/:id" element={<CasePage />} />
              <Route path="/admin/announcements" element={<AnnouncementsPage />} />
              <Route path="/admin/shortlists" element={<ShortlistsPage />} />
              <Route path="/admin/settings" element={<SettingsPage />} />
              <Route path="/admin/audit" element={<AuditPage />} />
              <Route path="/admin/system" element={<SystemPage />} />
              <Route path="/admin/admins" element={me.role==="super_admin"?<AdminsPage />:<Navigate to="/admin" replace/>} />
              <Route path="*" element={<Navigate to="/admin" replace />} />
            </Routes>
            </m.div>
          </Suspense>
        </ConfirmProvider>
      </main>
    </div>
  )
}

export function AdminTitle({ title, children, sub }: { title: string; children?: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <p className="prompt"><b>❯</b> cynaptics {title.toLowerCase().split(/[^a-z]+/).filter(Boolean)[0]}</p>
        <h1 className="pixel mt-3 text-[32px] text-navy-900">{title}</h1>
        {sub && <div className="mt-2 text-sm text-navy-500">{sub}</div>}
      </div>
      {children}
    </div>
  )
}
