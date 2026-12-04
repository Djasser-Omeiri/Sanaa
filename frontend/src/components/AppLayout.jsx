import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useOutletContext } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { ArrowLeft, ClipboardList, Clock, FileCheck, LayoutDashboard, LogOut, MapPin, Search, Send, User } from 'lucide-react'
import { getMe } from '../api/auth.js'
import { useAuth } from '../auth/AuthContext.js'
import { initialsOf } from '../utils/format.js'
import { Avatar, LanguagePill, Logo } from './ui.jsx'

const NAV = {
  client: {
    items: [
      ['/client', 'menu.dashboard', LayoutDashboard],
      ['/client/workers', 'menu.findWorkers', Search],
      ['/client/requests', 'menu.myRequests', ClipboardList],
    ],
  },
  worker: {
    items: [
      ['/worker', 'menu.dashboard', LayoutDashboard],
      ['/worker/profile', 'menu.myProfile', User],
      ['/worker/nearby', 'menu.nearby', MapPin],
      ['/worker/applications', 'menu.myApplications', Send],
    ],
  },
  staff: {
    items: [
      ['/staff', 'menu.dashboard', LayoutDashboard],
      ['/staff/pending', 'menu.pendingPosts', FileCheck],
      ['/staff/history', 'menu.reviewHistory', Clock],
    ],
  },
}

export function AppLayout({ role }) {
  const { items } = NAV[role]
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

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <span className="sidebar-logo"><Logo /></span>
        <nav aria-label="Main">
          {items.map(([to, label, Icon]) => (
            <NavLink key={to} to={to} end={to.split('/').length === 2}>
              <Icon size={22} /><span>{t(label)}</span>
            </NavLink>
          ))}
        </nav>
        <button type="button" className="logout" onClick={logout}><LogOut size={22} /><span>{t('nav.logout')}</span></button>
      </aside>
      <main className="main"><Outlet context={{ initials, me }} /></main>
    </div>
  )
}

export function Page({ title, subtitle, back, actions, children }) {
  const { initials, me } = useOutletContext()
  return (
    <>
      <header className="topbar">
        <div><h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>
        <div className="topbar-actions">{actions}<LanguagePill compact /><span title={me?.full_name}><Avatar initials={initials} size="sm" /></span></div>
      </header>
      {back && <Link className="back-link" to={back.to}><ArrowLeft size={20} />{back.label}</Link>}
      {children}
    </>
  )
}
