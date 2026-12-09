import { useCallback } from 'react'
import { useLocation, useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Clock, Images, MapPin, ShieldCheck, Wrench } from 'lucide-react'
import { mediaUrl } from '../../api/client.js'
import { approveRequest, listStaffRequests, rejectRequest } from '../../api/requests.js'
import { Page } from '../../components/AppLayout.jsx'
import { ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { StatusBadge } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { loadTrades, tradeName } from '../../hooks/useTrades.js'
import { formatDate } from '../../utils/format.js'
import { DecidedCard, DecisionCard } from './Decision.jsx'
import { findModerated } from './posts.js'

// One client request with its photos, and the decision panel. Approved requests become visible to
// the workers of the trade nearby; rejected ones go back to the client, who can edit and resend them.
export default function RequestReview() {
  const { t, i18n } = useTranslation()
  const { id } = useParams()
  const fromHistory = useLocation().pathname.startsWith('/staff/history')
  const loader = useCallback(async () => {
    const [request, trades] = await Promise.all([findModerated(listStaffRequests, id), loadTrades()])
    return { request, trades }
  }, [id])
  const { status, data, error, retry } = useLoad(loader)
  const back = fromHistory
    ? { to: '/staff/history?kind=requests', label: t('staff.backToHistory') }
    : { to: '/staff/requests', label: t('staff.backToQueue') }

  let content
  if (status === 'loading') content = <LoadingState />
  else if (status === 'error') content = <ErrorState error={error} onRetry={retry} />
  else if (!data.request) content = <ErrorState error={{ message: t('staff.requests.notFound') }} />
  else {
    const { request, trades } = data
    content = (
      <div className="split">
        <section className="card stack">
          <div className="nearby-head">
            <h2><Wrench size={19} aria-hidden="true" />{tradeName(trades, request.trade_id)}</h2>
            <StatusBadge status={request.moderation_status} />
          </div>
          <small className="meta-line">
            <span><MapPin size={14} aria-hidden="true" /><span dir="auto">{request.general_area}</span></span>
            <span><Clock size={14} aria-hidden="true" />{t('staff.sentOn', { date: formatDate(request.updated_at ?? request.created_at, i18n.language) })}</span>
            <span><Images size={14} aria-hidden="true" />{t('staff.photoCount', { count: request.photos.length })}</span>
          </small>
          <p dir="auto" className="pre-line">{request.description}</p>
          {request.photos.length > 0 && (
            <ul className="photo-grid staff-photos">
              {request.photos.map((photo, index) => (
                <li className="photo-tile" key={photo.id}>
                  <a href={mediaUrl(photo.image)} target="_blank" rel="noreferrer" title={t('staff.openPhoto')}>
                    <img src={mediaUrl(photo.image)} alt={t('postForm.photoNumber', { number: index + 1 })} />
                  </a>
                </li>
              ))}
            </ul>
          )}
          <p className="note"><ShieldCheck size={18} aria-hidden="true" />{t('staff.requests.privacy')}</p>
          <p className="note">{t('staff.requests.checkList')}</p>
        </section>
        {request.moderation_status === 'pending'
          ? (
            <DecisionCard
              onApprove={() => approveRequest(request.id)}
              onReject={(reason) => rejectRequest(request.id, reason)}
              doneTo="/staff/requests"
              notices={{ approve: 'staff.requests.notices.approved', reject: 'staff.requests.notices.rejected' }}
              hint={t('staff.requests.decisionHint')}
              rejectHint={t('staff.requests.rejectHint')}
              reasonRequired={t('staff.requests.reasonRequired')}
              alreadyDecided={t('staff.requests.alreadyDecided')}
              reasonPlaceholder={t('staff.requests.reasonPlaceholder')}
            />
          )
          : <DecidedCard item={request} />}
      </div>
    )
  }

  return (
    <Page title={t('staff.requests.reviewTitle')} subtitle={t('staff.requests.reviewSubtitle')} back={back}>
      {content}
    </Page>
  )
}
