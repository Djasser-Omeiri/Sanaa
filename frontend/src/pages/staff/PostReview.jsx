import { useCallback, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Check, Clock, Images, X } from 'lucide-react'
import { mediaUrl } from '../../api/client.js'
import { approvePost, listStaffPosts, rejectPost } from '../../api/workers.js'
import { Page } from '../../components/AppLayout.jsx'
import { ErrorState, FormAlert, LoadingState } from '../../components/StatusViews.jsx'
import { Button, StatusBadge } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { formatDate } from '../../utils/format.js'
import { DECIDED } from './posts.js'

const REASON_MAX = 500

// There is no "one post" staff endpoint: look in the queue first, then in the decided posts.
async function findPost(id) {
  const postId = Number(id)
  const pending = await listStaffPosts('pending')
  const inQueue = pending.find((post) => post.id === postId)
  if (inQueue) return inQueue
  const decided = (await Promise.all(DECIDED.map(listStaffPosts))).flat()
  return decided.find((post) => post.id === postId) ?? null
}

// Approve, or reject with a reason the worker will see (B2.2). Only pending posts can be decided.
function DecisionCard({ post }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [reason, setReason] = useState('')
  const [reasonError, setReasonError] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(null) // 'approve' | 'reject'

  async function decide(kind) {
    if (kind === 'reject' && !reason.trim()) {
      setReasonError(t('staff.reasonRequired'))
      return
    }
    setBusy(kind)
    setError('')
    try {
      if (kind === 'approve') await approvePost(post.id)
      else await rejectPost(post.id, reason)
      navigate('/staff/pending', { state: { notice: kind === 'approve' ? 'staff.notices.approved' : 'staff.notices.rejected' } })
    } catch (err) {
      // 409: another staff member decided this post in the meantime
      setError(err.status === 409 ? t('staff.alreadyDecided') : (err.fields?.rejection_reason ?? err.message))
      setBusy(null)
    }
  }

  return (
    <aside className="card stack decision-card">
      <h3>{t('staff.decision')}</h3>
      <p className="muted">{t('staff.decisionHint')}</p>
      <FormAlert>{error}</FormAlert>
      <Button variant="success" className="btn-block" onClick={() => decide('approve')} disabled={Boolean(busy)}>
        <Check size={18} aria-hidden="true" />{busy === 'approve' ? t('common.sending') : t('staff.approve')}
      </Button>
      <div className="decision-or"><span>{t('staff.or')}</span></div>
      <div className={`field ${reasonError ? 'invalid' : ''}`}>
        <label htmlFor="reject-reason">{t('staff.reason')} <span className="required">*</span></label>
        <textarea
          id="reject-reason"
          dir="auto"
          rows="4"
          maxLength={REASON_MAX}
          placeholder={t('staff.reasonPlaceholder')}
          value={reason}
          onChange={(event) => { setReason(event.target.value); setReasonError('') }}
          aria-invalid={Boolean(reasonError)}
        />
        {reasonError && <p className="form-error">{reasonError}</p>}
      </div>
      <Button variant="danger" className="btn-block" onClick={() => decide('reject')} disabled={Boolean(busy)}>
        <X size={18} aria-hidden="true" />{busy === 'reject' ? t('common.sending') : t('staff.reject')}
      </Button>
      <small className="muted">{t('staff.rejectHint')}</small>
    </aside>
  )
}

// A decided post (opened from the history): who decided is not shown, only the result and the date.
function DecidedCard({ post }) {
  const { t, i18n } = useTranslation()
  return (
    <aside className={`card stack decision-card decided-${post.moderation_status}`}>
      <h3>{t('staff.decision')}</h3>
      <StatusBadge status={post.moderation_status} />
      <small className="meta-line"><span><Clock size={14} aria-hidden="true" />{t('staff.decidedOn', { date: formatDate(post.reviewed_at, i18n.language) })}</span></small>
      {post.rejection_reason && <p className="staff-reason"><b>{t('staff.reason')}</b> <bdi>{post.rejection_reason}</bdi></p>}
    </aside>
  )
}

// One portfolio post with all its photos, and the decision panel (FP4).
export default function PostReview() {
  const { t, i18n } = useTranslation()
  const { id } = useParams()
  const fromHistory = useLocation().pathname.startsWith('/staff/history')
  const loader = useCallback(() => findPost(id), [id])
  const { status, data: post, error, retry } = useLoad(loader)
  const back = fromHistory
    ? { to: '/staff/history', label: t('staff.backToHistory') }
    : { to: '/staff/pending', label: t('staff.backToQueue') }

  let content
  if (status === 'loading') content = <LoadingState />
  else if (status === 'error') content = <ErrorState error={error} onRetry={retry} />
  else if (!post) content = <ErrorState error={{ message: t('staff.notFound') }} />
  else {
    content = (
      <div className="split">
        <section className="card stack">
          <div className="nearby-head">
            <h2 dir="auto">{post.title}</h2>
            <StatusBadge status={post.moderation_status} />
          </div>
          <small className="meta-line">
            <span><Clock size={14} aria-hidden="true" />{t('staff.sentOn', { date: formatDate(post.updated_at, i18n.language) })}</span>
            <span><Images size={14} aria-hidden="true" />{t('staff.photoCount', { count: post.photos.length })}</span>
          </small>
          <p dir="auto" className="pre-line">{post.description}</p>
          <ul className="photo-grid staff-photos">
            {post.photos.map((photo, index) => (
              <li className="photo-tile" key={photo.id}>
                <a href={mediaUrl(photo.image)} target="_blank" rel="noreferrer" title={t('staff.openPhoto')}>
                  <img src={mediaUrl(photo.image)} alt={t('postForm.photoNumber', { number: index + 1 })} />
                </a>
              </li>
            ))}
          </ul>
          <p className="note">{t('staff.checkList')}</p>
        </section>
        {post.moderation_status === 'pending' ? <DecisionCard post={post} /> : <DecidedCard post={post} />}
      </div>
    )
  }

  return (
    <Page title={t('staff.reviewTitle')} subtitle={t('staff.reviewSubtitle')} back={back}>
      {content}
    </Page>
  )
}
