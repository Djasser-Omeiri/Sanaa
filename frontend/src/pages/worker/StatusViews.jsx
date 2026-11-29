import { AlertCircle, Loader2, RotateCcw } from 'lucide-react'
import { Button } from '../../components/ui.jsx'

export function EmptyState({ icon: Icon, title, text, action }) {
  return (
    <div className="card empty-state">
      <span className="empty-icon"><Icon size={30} aria-hidden="true" /></span>
      <h3>{title}</h3>
      <p>{text}</p>
      {action}
    </div>
  )
}

export function LoadingState({ label = 'Loading…' }) {
  return (
    <div className="card empty-state" role="status">
      <Loader2 className="spin" size={30} aria-hidden="true" />
      <p>{label}</p>
    </div>
  )
}

export function ErrorState({ error, onRetry }) {
  return (
    <div className="card empty-state" role="alert">
      <span className="empty-icon error"><AlertCircle size={30} aria-hidden="true" /></span>
      <h3>Something went wrong</h3>
      <p>{error?.message ?? 'Please try again.'}</p>
      <Button variant="outline" onClick={onRetry}><RotateCcw size={16} aria-hidden="true" />Try again</Button>
    </div>
  )
}

export function FormAlert({ children }) {
  if (!children) return null
  return <div className="form-alert" role="alert"><AlertCircle size={18} aria-hidden="true" />{children}</div>
}
