import { lazy, Suspense, useCallback, useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { BadgeCheck, CheckCircle2, ChevronDown, ChevronUp, Circle, Clock, MapPin, Phone, ShieldCheck, Star, UserCheck, Users, Wrench } from 'lucide-react'
import { mediaUrl } from '../../api/client.js'
import { completeRequest, confirmWorker, getRequest, listApplicants } from '../../api/requests.js'
import { getRequestReview } from '../../api/reviews.js'
import { Page } from '../../components/AppLayout.jsx'
import { ConfirmAction } from '../../components/ConfirmAction.jsx'
import { EmptyState, ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { Avatar, Badge, Button, Stars, StatusBadge } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { useNotice } from '../../hooks/useNotice.js'
import { loadTrades, tradeName } from '../../hooks/useTrades.js'
import { formatDate, initialsOf } from '../../utils/format.js'

const AreaMap = lazy(() => import('../../components/AreaMap.jsx'))

// A phone number as a link the client can tap to call (phones are shown to the request owner only, FP8).
function PhoneLink({ phone }) {
  const { t } = useTranslation()
  if (!phone) return <span className="muted">{t('ownerRequest.noPhone')}</span>
  return <a className="btn btn-soft phone-link" href={`tel:${phone.replace(/\s+/g, '')}`} dir="ltr"><Phone size={16} aria-hidden="true" />{phone}</a>
}

function WorkerScore({ score, count }) {
  const { t, i18n } = useTranslation()
  if (!count) return <small className="muted">{t('ownerRequest.noReviews')}</small>
  return (
    <span className="score small-score">
      <Stars value={score} />
      <b>{new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 }).format(score)}</b>
      <small className="muted">{t('ownerRequest.reviewCount', { count })}</small>
    </span>
  )
}

// One applicant: name, phone, trades, score and, on demand, their approved portfolio (C2.3).
function ApplicantCard({ applicant, onConfirm }) {
  const { t, i18n } = useTranslation()
  const [open, setOpen] = useState(false)
  const posts = applicant.portfolio
  return (
    <article className={`card applicant-card app-${applicant.status}`}>
      <div className="applicant-head">
        <Avatar initials={initialsOf(applicant.full_name)} />
        <div className="applicant-id">
          <h3 dir="auto">{applicant.full_name}</h3>
          <div className="chip-row">{applicant.trades.map((name) => <Badge key={name}>{name}</Badge>)}</div>
        </div>
        <StatusBadge status={applicant.status} />
      </div>
      <div className="applicant-facts">
        <WorkerScore score={applicant.score} count={applicant.review_count} />
        <small><Clock size={14} aria-hidden="true" />{t('ownerRequest.appliedOn', { date: formatDate(applicant.applied_at, i18n.language) })}</small>
      </div>
      {applicant.bio && <p className="clamp-3" dir="auto">{applicant.bio}</p>}
      <div className="applicant-actions">
        <PhoneLink phone={applicant.phone} />
        {onConfirm && (
          <ConfirmAction
            icon={UserCheck}
            label={t('ownerRequest.confirm.button')}
            question={t('ownerRequest.confirm.question', { name: applicant.full_name })}
            confirmLabel={t('ownerRequest.confirm.yes')}
            variant="success"
            onConfirm={() => onConfirm(applicant)}
          />
        )}
        {posts.length > 0 ? (
          <button type="button" className="btn btn-outline" aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? <ChevronUp size={16} aria-hidden="true" /> : <ChevronDown size={16} aria-hidden="true" />}
            {open ? t('ownerRequest.hidePortfolio') : t('ownerRequest.showPortfolio', { count: posts.length })}
          </button>
        ) : <small className="muted">{t('ownerRequest.noPortfolio')}</small>}
      </div>
      {open && (
        <div className="applicant-portfolio">
          {posts.map((post) => (
            <section key={post.id} className="applicant-post">
              <h4 dir="auto">{post.title}</h4>
              <p dir="auto">{post.description}</p>
              <ul className="thumb-row">
                {post.photos.map((photo, index) => (
                  <li key={photo.id}><a href={mediaUrl(photo.image)} target="_blank" rel="noreferrer"><img src={mediaUrl(photo.image)} alt={t('postForm.photoNumber', { number: index + 1 })} /></a></li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </article>
  )
}

// Published -> worker confirmed -> completed, with the dates the backend records.
function Progress({ request }) {
  const { t, i18n } = useTranslation()
  const steps = [
    ['published', request.created_at],
    ['worker_confirmed', request.confirmed_at],
    ['completed', request.completed_at],
  ]
  return (
    <ol className="progress-steps">
      {steps.map(([key, date]) => (
        <li key={key} className={date ? 'done' : ''}>
          {date ? <CheckCircle2 size={18} aria-hidden="true" /> : <Circle size={18} aria-hidden="true" />}
          <span><b>{t(`ownerRequest.steps.${key}`)}</b>{date && <small>{formatDate(date, i18n.language)}</small>}</span>
        </li>
      ))}
    </ol>
  )
}

// What the owner can do next with the confirmed worker: mark the job completed (C3.3), then review (B3.3).
function ConfirmedWorkerCard({ request, worker, onCompleted }) {
  const { t } = useTranslation()
  const reviewed = Boolean(request.review)
  return (
    <section className="card stack confirmed-worker">
      <h3><CheckCircle2 size={18} aria-hidden="true" />{t('ownerRequest.confirmedWorker')}</h3>
      <div className="person"><Avatar initials={initialsOf(worker.full_name)} /><strong dir="auto">{worker.full_name}</strong></div>
      <PhoneLink phone={worker.phone} />
      {request.status === 'worker_confirmed' && (
        <div className="next-step">
          <p>{t('ownerRequest.complete.hint')}</p>
          <ConfirmAction
            icon={BadgeCheck}
            label={t('ownerRequest.complete.button')}
            question={t('ownerRequest.complete.question')}
            confirmLabel={t('ownerRequest.complete.yes')}
            onConfirm={onCompleted}
          />
        </div>
      )}
      {request.status === 'completed' && (
        <div className="next-step">
          {reviewed
            ? <p className="done-line"><Star size={16} aria-hidden="true" />{t('ownerRequest.review.done')}</p>
            : (
              <>
                <p>{t('ownerRequest.review.hint', { name: worker.full_name })}</p>
                <Button to={`/client/requests/${request.id}/review`}><Star size={16} aria-hidden="true" />{t('ownerRequest.review.button')}</Button>
              </>
            )}
        </div>
      )}
    </section>
  )
}

function OwnerView({ request, applicants, trades, onChanged }) {
  const { t, i18n } = useTranslation()
  const center = useMemo(() => [Number(request.latitude), Number(request.longitude)], [request.latitude, request.longitude])
  const worker = request.confirmed_worker
  return (
    <>
      <div className="split">
        <section className="card stack">
          <div className="nearby-head">
            <h2><Wrench size={19} aria-hidden="true" />{tradeName(trades, request.trade_id)}</h2>
            <StatusBadge status={request.status} />
          </div>
          <p dir="auto" className="pre-line">{request.description}</p>
          <small className="meta-line">
            <span><MapPin size={14} aria-hidden="true" /><span dir="auto">{request.general_area}</span></span>
            <span><Clock size={14} aria-hidden="true" />{formatDate(request.created_at, i18n.language)}</span>
          </small>
          {request.photos.length > 0 && (
            <ul className="photo-grid request-photos">
              {request.photos.map((photo, index) => (
                <li className="photo-tile" key={photo.id}>
                  <a href={mediaUrl(photo.image)} target="_blank" rel="noreferrer"><img src={mediaUrl(photo.image)} alt={t('postForm.photoNumber', { number: index + 1 })} /></a>
                </li>
              ))}
            </ul>
          )}
          <Progress request={request} />
        </section>
        <aside className="stack">
          {worker && (
            <ConfirmedWorkerCard
              request={request}
              worker={worker}
              onCompleted={async () => { await completeRequest(request.id); onChanged('ownerRequest.notices.completed') }}
            />
          )}
          <section className="card stack map-card">
            <h3>{t('ownerRequest.location')}</h3>
            <Suspense fallback={<div className="location-map map">{t('common.loading')}</div>}>
              <AreaMap center={center} label={t('ownerRequest.mapLabel')} />
            </Suspense>
            <p className="note"><ShieldCheck size={18} aria-hidden="true" />{t('ownerRequest.locationPrivacy')}</p>
          </section>
        </aside>
      </div>

      <div className="section-heading">
        <h2><Users size={19} aria-hidden="true" /> {t('ownerRequest.applicants', { count: applicants.length })}</h2>
        <small className="meta-line"><span><ShieldCheck size={14} aria-hidden="true" />{t('ownerRequest.phonePrivacy')}</span></small>
      </div>
      {applicants.length === 0 ? (
        <EmptyState icon={Star} title={t('ownerRequest.noApplicantsTitle')} text={request.status === 'open' ? t('ownerRequest.noApplicantsText') : undefined} />
      ) : (
        <>
          {request.status === 'open' && <p className="note"><UserCheck size={18} aria-hidden="true" />{t('ownerRequest.confirm.note')}</p>}
          <div className="stack">
            {applicants.map((applicant) => (
              <ApplicantCard
                key={applicant.application_id}
                applicant={applicant}
                // only an open request can get a worker, and only an applicant still waiting can be chosen (C3.1)
                onConfirm={request.status === 'open' && applicant.status === 'applied'
                  ? async () => { await confirmWorker(request.id, applicant.application_id); onChanged('ownerRequest.notices.confirmed') }
                  : undefined}
              />
            ))}
          </div>
        </>
      )}
    </>
  )
}

// GET requests/{id} as the owner (C2.5) and GET requests/{id}/applications (C2.3).
export default function ClientRequestDetail() {
  const { t } = useTranslation()
  const { id } = useParams()
  const loader = useCallback(async () => {
    const [found, trades] = await Promise.all([getRequest(id), loadTrades()])
    // A completed request: ask the server whether the owner already rated it (works on any device).
    const review = found.view === 'owner' && found.status === 'completed' ? await getRequestReview(id) : null
    const request = { ...found, review }
    // Only the owner gets the full view and the applicants (a worker view means it is not theirs).
    const applicants = request.view === 'owner' ? await listApplicants(id) : []
    return { request, applicants, trades }
  }, [id])
  const { status, data, error, retry, reload } = useLoad(loader)
  const reviewNotice = useNotice() // set by the review form after the review is sent
  const [actionNotice, setActionNotice] = useState('')
  const notice = actionNotice || reviewNotice
  const onChanged = (key) => { setActionNotice(key); reload() }

  let content
  if (status === 'loading') content = <LoadingState />
  // 403 (not your request) and 404 (unknown request) cannot be fixed by retrying
  else if (status === 'error') content = <ErrorState error={error} onRetry={error?.status >= 500 || !error?.status ? retry : undefined} />
  else if (data.request.view !== 'owner') content = <ErrorState error={{ message: t('ownerRequest.notYours') }} />
  else content = <OwnerView {...data} onChanged={onChanged} />

  return (
    <Page title={t('ownerRequest.title')} subtitle={t('ownerRequest.subtitle')} back={{ to: '/client/requests', label: t('ownerRequest.back') }}>
      {notice && <p className="flash" role="status"><CheckCircle2 size={18} aria-hidden="true" />{t(notice)}</p>}
      {content}
    </Page>
  )
}
