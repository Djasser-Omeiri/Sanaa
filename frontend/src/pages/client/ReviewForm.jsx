import { useCallback, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Send, Star } from 'lucide-react'
import { getRequest } from '../../api/requests.js'
import { createReview, rememberReviewed, wasReviewed } from '../../api/reviews.js'
import { Page } from '../../components/AppLayout.jsx'
import { EmptyState, ErrorState, FormAlert, LoadingState } from '../../components/StatusViews.jsx'
import { Avatar, Button } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { loadTrades, tradeName } from '../../hooks/useTrades.js'
import { initialsOf } from '../../utils/format.js'

const COMMENT_MAX = 1000

// Five tappable stars (a radio group, so the keyboard arrows work too).
function RatingInput({ value, onChange }) {
  const { t } = useTranslation()
  const [hover, setHover] = useState(0)
  const shown = hover || value
  return (
    <div className="rating-picker" role="radiogroup" aria-label={t('review.ratingLabel')} onMouseLeave={() => setHover(0)}>
      {[1, 2, 3, 4, 5].map((n) => (
        <label key={n} className={n <= shown ? 'on' : ''} onMouseEnter={() => setHover(n)}>
          <input type="radio" name="rating" value={n} checked={value === n} onChange={() => onChange(n)} />
          <Star size={36} fill={n <= shown ? 'currentColor' : 'none'} aria-hidden="true" />
          <span className="sr-only">{t('review.stars', { count: n })}</span>
        </label>
      ))}
      <b className="rating-word" aria-live="polite">{shown ? t(`review.words.${shown}`) : t('review.pick')}</b>
    </div>
  )
}

function ReviewFormBody({ request, trades }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const worker = request.confirmed_worker
  const [rating, setRating] = useState(0)
  const [comment, setComment] = useState('')
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)
  const back = `/client/requests/${request.id}`

  async function submit(event) {
    event.preventDefault()
    if (!rating) return setError(t('review.ratingRequired'))
    setSending(true)
    setError('')
    try {
      await createReview(request.id, { rating, comment })
      rememberReviewed(request.id)
      navigate(back, { state: { notice: 'ownerRequest.notices.reviewed' } })
    } catch (err) {
      // 409 "already has a review": remember it so the detail page stops offering the form
      if (err.status === 409 && /review/i.test(err.message)) rememberReviewed(request.id)
      setError(err.fields?.rating ?? err.fields?.comment ?? err.message)
      setSending(false)
    }
  }

  return (
    <form className="card review-card" onSubmit={submit} noValidate>
      <div className="review-who">
        <Avatar initials={initialsOf(worker.full_name)} size="lg" />
        <h2 dir="auto">{t('review.rateName', { name: worker.full_name })}</h2>
        <p>{tradeName(trades, request.trade_id)} · <span dir="auto">{request.general_area}</span></p>
      </div>
      <RatingInput value={rating} onChange={(n) => { setRating(n); setError('') }} />
      <div className="field">
        <label htmlFor="review-comment">{t('review.comment')} <small className="field-hint">{t('review.optional')}</small></label>
        <textarea id="review-comment" dir="auto" rows="4" maxLength={COMMENT_MAX} placeholder={t('review.commentPlaceholder')} value={comment} onChange={(event) => setComment(event.target.value)} />
        <small className="field-hint counter">{comment.length}/{COMMENT_MAX}</small>
      </div>
      <p className="note">{t('review.publicNote')}</p>
      <FormAlert>{error}</FormAlert>
      <div className="form-footer">
        <Button variant="outline" to={back}>{t('common.cancel')}</Button>
        <Button type="submit" disabled={sending}><Send size={16} aria-hidden="true" />{sending ? t('common.sending') : t('review.submit')}</Button>
      </div>
    </form>
  )
}

// The client rates the confirmed worker once the job is completed (FP10, backend B3.3).
export default function ReviewForm() {
  const { t } = useTranslation()
  const { id } = useParams()
  const loader = useCallback(() => Promise.all([getRequest(id), loadTrades()]).then(([request, trades]) => ({ request, trades })), [id])
  const { status, data, error, retry } = useLoad(loader)

  let content
  if (status === 'loading') content = <LoadingState />
  else if (status === 'error') content = <ErrorState error={error} onRetry={error?.status >= 500 || !error?.status ? retry : undefined} />
  else if (data.request.view !== 'owner') content = <ErrorState error={{ message: t('ownerRequest.notYours') }} />
  else if (data.request.status !== 'completed' || !data.request.confirmed_worker) {
    content = <EmptyState icon={Star} title={t('review.notYetTitle')} text={t('review.notYetText')} action={<Button variant="soft" to={`/client/requests/${id}`}>{t('review.backToRequest')}</Button>} />
  } else if (data.request.review || wasReviewed(id)) {
    content = <EmptyState icon={Star} title={t('review.alreadyTitle')} text={t('review.alreadyText')} action={<Button variant="soft" to={`/client/requests/${id}`}>{t('review.backToRequest')}</Button>} />
  } else content = <ReviewFormBody request={data.request} trades={data.trades} />

  return (
    <Page title={t('review.title')} subtitle={t('review.subtitle')} back={{ to: `/client/requests/${id}`, label: t('review.backToRequest') }}>
      {content}
    </Page>
  )
}
