import { Suspense, useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useOutletContext } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { ArrowLeft, ClipboardList, Clock, FileCheck, LayoutDashboard, LogOut, MapPin, Search, Send, User } from 'lucide-react'
import { getMe } from '../api/auth.js'
import { useAuth } from '../auth/AuthContext.js'
import { initialsOf } from '../utils/format.js'
import { useUnreadCount } from '../hooks/useUnreadCount.js'
import { NotificationBell } from './NotificationBell.jsx'
import { LoadingState } from './StatusViews.jsx'
import { Avatar, LanguagePill, Logo } from './ui.jsx'

// [path, full label (sidebar), short label (phone bottom bar), icon]
const NAV = {
  client: [
    ['/client', 'menu.dashboard', 'menu.short.home', LayoutDashboard],
    ['/client/workers', 'menu.findWorkers', 'menu.short.search', Search],
    ['/client/requests', 'menu.myRequests', 'menu.short.requests', ClipboardList],
  ],
  worker: [
    ['/worker', 'menu.dashboard', 'menu.short.home', LayoutDashboard],
    ['/worker/profile', 'menu.myProfile', 'menu.short.profile', User],
    ['/worker/nearby', 'menu.nearby', 'menu.short.nearby', MapPin],
    ['/worker/applications', 'menu.myApplications', 'menu.short.applications', Send],
  ],
  staff: [
    ['/staff', 'menu.dashboard', 'menu.short.home', LayoutDashboard],
    ['/staff/pending', 'menu.pendingPosts', 'menu.short.posts', FileCheck],
    ['/staff/requests', 'menu.clientRequests', 'menu.short.clientRequests', ClipboardList],
    ['/staff/history', 'menu.reviewHistory', 'menu.short.history', Clock],
  ],
}

// Desktop: a sidebar. Phones: the same links become a bottom tab bar (styles/global.css).
export function AppLayout({ role }) {
  const { logout } = useAuth()
  const { t } = useTranslation()
  // The JWT has no name, so the avatar initials come from GET me.
  const [me, setMe] = useState(null)
  useEffect(() => {
    let active = true
    getMe().then((data) => active && setMe(data), () => {})
    return () => { active = false }
  }, [])
  const initials = me ? initialsOf(me.full_name) : ''
  // Clients and workers receive notifications (M4.4); staff do not, so they have no bell.
  const notified = role === 'client' || role === 'worker'
  const { count: unread, refresh: refreshUnread } = useUnreadCount(notified)

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <Link className="sidebar-logo" to={`/${role}`} title={t('menu.dashboard')}><Logo /></Link>
        <nav aria-label={t('menu.label')}>
          {NAV[role].map(([to, label, short, Icon]) => (
            <NavLink key={to} to={to} end={to.split('/').length === 2} title={t(label)} aria-label={t(label)}>
              <span className="nav-icon"><Icon size={22} aria-hidden="true" /></span>
              <span className="nav-label">{t(label)}</span>
              <span className="nav-short">{t(short)}</span>
            </NavLink>
          ))}
          <button type="button" className="logout" onClick={logout} title={t('nav.logout')} aria-label={t('nav.logout')}>
            <span className="nav-icon"><LogOut size={22} aria-hidden="true" /></span>
            <span className="nav-label">{t('nav.logout')}</span>
            <span className="nav-short">{t('nav.logout')}</span>
          </button>
        </nav>
      </aside>
      <main className="main">
        {/* pages loaded on demand (the staff screens) show the loader while their code arrives */}
        <Suspense fallback={<LoadingState />}><Outlet context={{ initials, me, role, notified, unread, refreshUnread }} /></Suspense>
      </main>
    </div>
  )
}

export function Page({ title, subtitle, back, actions, children }) {
  const { initials, me, role, notified, unread } = useOutletContext()
  const { t } = useTranslation()
  return (
    <>
      <header className="topbar">
        <div className="topbar-title"><h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>
        <div className="topbar-actions">
          {/* on phones the sidebar is gone, so the app bar shows the logo */}
          <Link className="topbar-logo" to={`/${role}`} title={t('menu.dashboard')}><Logo /></Link>
          {actions}
          {notified && <NotificationBell role={role} count={unread} />}
          <LanguagePill compact />
          <span title={me?.full_name}><Avatar initials={initials} size="sm" /></span>
        </div>
      </header>
      {back && <Link className="back-link" to={back.to}><ArrowLeft size={20} aria-hidden="true" />{back.label}</Link>}
      {children}
    </>
  )
}
