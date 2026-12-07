import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { FormAlert } from './StatusViews.jsx'
import { Button } from './ui.jsx'

// A button for an action that cannot be undone (confirm a worker, complete a job):
// the first click asks the question, the second one runs `onConfirm`.
// A failure (for example 409 when someone else changed the request) is shown under the buttons.
export function ConfirmAction({ icon: Icon, label, question, confirmLabel, variant = 'primary', onConfirm }) {
  const { t } = useTranslation()
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function run() {
    setBusy(true)
    setError('')
    try {
      await onConfirm()
      setAsking(false)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  if (!asking) {
    return (
      <Button variant={variant} onClick={() => setAsking(true)}>
        {Icon && <Icon size={16} aria-hidden="true" />}{label}
      </Button>
    )
  }
  return (
    <div className="confirm-box" role="group" aria-label={label}>
      <p>{question}</p>
      <FormAlert>{error}</FormAlert>
      <div className="confirm-buttons">
        <Button variant="outline" onClick={() => { setAsking(false); setError('') }} disabled={busy}>{t('common.cancel')}</Button>
        <Button variant={variant} onClick={run} disabled={busy}>
          {Icon && <Icon size={16} aria-hidden="true" />}{busy ? t('common.sending') : confirmLabel}
        </Button>
      </div>
    </div>
  )
}
