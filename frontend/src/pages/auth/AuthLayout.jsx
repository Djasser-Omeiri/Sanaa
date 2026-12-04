import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { MapPin, ShieldCheck, Star } from 'lucide-react'
import { LanguagePill, Logo } from '../../components/ui.jsx'

const PERKS = [
  [ShieldCheck, 'perks.approved'],
  [MapPin, 'perks.nearby'],
  [Star, 'perks.ratings'],
]

// The construction illustration (src/assets/construction_*.png) is the page background; see styles/auth.css.
export function AuthLayout({ title, subtitle, children }) {
  const { t } = useTranslation()
  return (
    <div className="auth-page">
      <header className="auth-top">
        <Link to="/" aria-label="SANAA home"><Logo /></Link>
        <LanguagePill />
      </header>
      <main className="auth-main">
        <section className="auth-card">
          <h1>{title}</h1>
          <p className="auth-subtitle">{subtitle}</p>
          {children}
        </section>
        <ul className="auth-perks">
          {PERKS.map(([Icon, key]) => <li key={key}><Icon size={18} aria-hidden="true" />{t(key)}</li>)}
        </ul>
      </main>
    </div>
  )
}
