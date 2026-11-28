import { Link, NavLink, Outlet, useOutletContext } from 'react-router-dom'
import { ArrowLeft, ClipboardList, Clock, FileCheck, LayoutDashboard, LogOut, MapPin, Search, Send, User } from 'lucide-react'
import { useAuth } from '../auth/AuthContext.js'
import { Avatar, LanguagePill, Logo } from './ui.jsx'
import {useTranslation } from 'react-i18next'

const NAV = {
  client: {
    initials: 'YB',
    items: [
      ['/client', 'menu.dashboard', LayoutDashboard],
      ['/client/workers', 'menu.findWorkers', Search],
      ['/client/requests', 'menu.myRequests', ClipboardList],
    ],
  },
  worker: {
    initials: 'AB',
    items: [
      ['/worker', 'menu.dashboard', LayoutDashboard],
      ['/worker/profile', 'menu.myProfile', User],
      ['/worker/nearby', 'menu.nearby', MapPin],
      ['/worker/applications', 'menu.myApplications', Send],
    ],
  },
  staff: {
    initials: 'ST',
    items: [
      ['/staff', 'menu.dashboard', LayoutDashboard],
      ['/staff/pending', 'menu.pendingPosts', FileCheck],
      ['/staff/history', 'menu.reviewHistory', Clock],
    ],
  },
}

export function AppLayout({ role }) {
  const { initials, items } = NAV[role]
  const { logout } = useAuth()
  const { t,i18n }= useTranslation()
  console.log('APPLAYOUT RENDER', t('nav.logout'))
  console.log('LANG:', i18n.language, t('menu.dashboard'))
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
      <main className="main"><Outlet context={{ initials }} /></main>
    </div>
  )
}

export function Page({ title, subtitle, back, actions, children }) {
  const { initials } = useOutletContext()
  return (
    
    <>
      <header className="topbar">
        <div><h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>
        <div className="topbar-actions">{actions}<LanguagePill compact /><Avatar initials={initials} size="sm" /></div>
      </header>
      {back && <Link className="back-link" to={back.to}><ArrowLeft size={20} />{back.label}</Link>}
      {children}
    </>
  )
}
