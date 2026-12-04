import { useTranslation } from 'react-i18next'
import { AlertCircle, Loader2, RotateCcw } from 'lucide-react'
import { Button } from './ui.jsx'

// Shared states of every screen that loads data: loading, failed (with retry) and empty.

export function EmptyState({ icon: Icon, title, text, action }) {
  return (
    <div className="card empty-state">
      <span className="empty-icon"><Icon size={30} aria-hidden="true" /></span>
      <h3>{title}</h3>
      {text && <p>{text}</p>}
      {action}
    </div>
  )
}

export function LoadingState({ label }) {
  const { t } = useTranslation()
  return (
    <div className="card empty-state" role="status">
      <Loader2 className="spin" size={30} aria-hidden="true" />
      <p>{label ?? t('common.loading')}</p>
    </div>
  )
}

export function ErrorState({ error, onRetry }) {
  const { t } = useTranslation()
  return (
    <div className="card empty-state" role="alert">
      <span className="empty-icon error"><AlertCircle size={30} aria-hidden="true" /></span>
      <h3>{t('common.errorTitle')}</h3>
      <p>{error?.message ?? t('common.error')}</p>
      {onRetry && <Button variant="outline" onClick={onRetry}><RotateCcw size={16} aria-hidden="true" />{t('common.retry')}</Button>}
    </div>
  )
}

export function FormAlert({ children }) {
  if (!children) return null
  return <div className="form-alert" role="alert"><AlertCircle size={18} aria-hidden="true" />{children}</div>
}
