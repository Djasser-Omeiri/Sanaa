import { Link } from 'react-router-dom'
import { Button, LanguagePill, Logo } from '../components/ui.jsx'
import { useTranslation } from 'react-i18next'

export function Home() {
  const { t } = useTranslation()
  return (
    <div className="auth">
      <header><Link to="/" aria-label="SANAA home"><Logo /></Link><LanguagePill /></header>
      <section className="home-copy">
        <h1>SANAA</h1>
<p>{t('home.description')}</p>
        <div><Button to="/login">{t('nav.login')}</Button><Button to="/register" variant="outline">{t('nav.register')}</Button></div>
      </section>
    </div>
  )
}
