import { useCallback } from 'react'
import { useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Clock, MapPin, ShieldCheck, Wrench } from 'lucide-react'
import { mediaUrl } from '../../api/client.js'
import { getRequest } from '../../api/requests.js'
import { Page } from '../../components/AppLayout.jsx'
import { ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { StatusBadge } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { loadTrades, tradeName } from '../../hooks/useTrades.js'
import { formatDate } from '../../utils/format.js'

// The worker's own application to this request, when there is one (my_application in C2.5).
function ApplicationStatus({ request }) {
  const { t } = useTranslation()
  const application = request.my_application
  if (application) {
    return (
      <aside className="card stack apply-card">
        <h3>{t('requestDetail.yourApplication')}</h3>
        <StatusBadge status={application.status} />
        <p>{t(`requestDetail.applicationInfo.${application.status}`)}</p>
      </aside>
    )
  }
  if (request.status !== 'open') {
    return (
      <aside className="card stack apply-card">
        <p>{t('requestDetail.closed')}</p>
      </aside>
    )
  }
  return null
}

// GET requests/{id} as a worker (C2.5): general area only, photos only while the request is open.
export default function WorkerRequestDetail() {
  const { t, i18n } = useTranslation()
  const { id } = useParams()
  const loader = useCallback(async () => {
    const [request, trades] = await Promise.all([getRequest(id), loadTrades()])
    return { request, trades }
  }, [id])
  const { status, data, error, retry } = useLoad(loader)

  let content
  if (status === 'loading') content = <LoadingState />
  // 403 (not allowed) and 404 (unknown request) cannot be fixed by retrying
  else if (status === 'error') content = <ErrorState error={error} onRetry={error?.status >= 500 || !error?.status ? retry : undefined} />
  else {
    const { request, trades } = data
    content = (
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
          <p className="note"><ShieldCheck size={18} aria-hidden="true" />{t('requestDetail.privacy')}</p>
        </section>
        <div className="stack">
          <ApplicationStatus request={request} />
        </div>
      </div>
    )
  }

  return (
    <Page title={t('requestDetail.title')} subtitle={t('requestDetail.subtitle')} back={{ to: '/worker/nearby', label: t('requestDetail.back') }}>
      {content}
    </Page>
  )
}
