import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Check, Clock, X } from 'lucide-react'
import { FormAlert } from '../../components/StatusViews.jsx'
import { Button, StatusBadge } from '../../components/ui.jsx'
import { formatDate } from '../../utils/format.js'

const REASON_MAX = 500

// Approve, or reject with a reason the author will see. Used for worker posts (B2.2) and client
// requests (request moderation). Only pending items can be decided: a 409 means another staff
// member decided first. After the decision, goes back to `doneTo` with a one-time notice.
export function DecisionCard({ onApprove, onReject, doneTo, notices, hint, rejectHint, reasonRequired, alreadyDecided, reasonPlaceholder }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [reason, setReason] = useState('')
  const [reasonError, setReasonError] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(null) // 'approve' | 'reject'

  async function decide(kind) {
    if (kind === 'reject' && !reason.trim()) {
      setReasonError(reasonRequired)
      return
    }
    setBusy(kind)
    setError('')
    try {
      if (kind === 'approve') await onApprove()
      else await onReject(reason)
      navigate(doneTo, { state: { notice: notices[kind] } })
    } catch (err) {
      setError(err.status === 409 ? alreadyDecided : (err.fields?.rejection_reason ?? err.message))
      setBusy(null)
    }
  }

  return (
    <aside className="card stack decision-card">
      <h3>{t('staff.decision')}</h3>
      <p className="muted">{hint}</p>
      <FormAlert>{error}</FormAlert>
      <Button variant="success" className="btn-block" onClick={() => decide('approve')} disabled={Boolean(busy)}>
        <Check size={18} aria-hidden="true" />{busy === 'approve' ? t('common.sending') : t('staff.approveButton')}
      </Button>
      <div className="decision-or"><span>{t('staff.or')}</span></div>
      <div className={`field ${reasonError ? 'invalid' : ''}`}>
        <label htmlFor="reject-reason">{t('staff.reason')} <span className="required">*</span></label>
        <textarea
          id="reject-reason"
          dir="auto"
          rows="4"
          maxLength={REASON_MAX}
          placeholder={reasonPlaceholder}
          value={reason}
          onChange={(event) => { setReason(event.target.value); setReasonError('') }}
          aria-invalid={Boolean(reasonError)}
        />
        {reasonError && <p className="form-error">{reasonError}</p>}
      </div>
      <Button variant="danger" className="btn-block" onClick={() => decide('reject')} disabled={Boolean(busy)}>
        <X size={18} aria-hidden="true" />{busy === 'reject' ? t('common.sending') : t('staff.rejectButton')}
      </Button>
      <small className="muted">{rejectHint}</small>
    </aside>
  )
}

// An item that was already decided (opened from the history): the result, the date and the reason.
export function DecidedCard({ item }) {
  const { t, i18n } = useTranslation()
  return (
    <aside className={`card stack decision-card decided-${item.moderation_status}`}>
      <h3>{t('staff.decision')}</h3>
      <StatusBadge status={item.moderation_status} />
      <small className="meta-line"><span><Clock size={14} aria-hidden="true" />{t('staff.decidedOn', { date: formatDate(item.reviewed_at, i18n.language) })}</span></small>
      {item.rejection_reason && <p className="staff-reason"><b>{t('staff.reason')}</b> <bdi>{item.rejection_reason}</bdi></p>}
    </aside>
  )
}
