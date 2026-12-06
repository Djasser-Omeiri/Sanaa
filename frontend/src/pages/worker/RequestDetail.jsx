import { useCallback, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { CheckCircle2, Clock, Info, MapPin, Send, ShieldCheck, Wrench } from 'lucide-react'
import { mediaUrl } from '../../api/client.js'
import { applyToRequest, getRequest } from '../../api/requests.js'
import { Page } from '../../components/AppLayout.jsx'
import { ErrorState, FormAlert, LoadingState } from '../../components/StatusViews.jsx'
import { Button, StatusBadge } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { loadTrades, tradeName } from '../../hooks/useTrades.js'
import { formatDate } from '../../utils/format.js'

// Apply to the request (D3.1, backend C2.1): one application per worker, open requests only.
function ApplyCard({ request, onApplied }) {
  const { t } = useTranslation()
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const application = request.my_application

  async function apply() {
    setSending(true)
    setError('')
    try {
      onApplied(await applyToRequest(request.id))
    } catch (err) {
      setError(err.message)
    } finally {
      setSending(false)
    }
  }

  if (application) {
    return (
      <aside className="card stack apply-card">
        <h3>{t('requestDetail.yourApplication')}</h3>
        <StatusBadge status={application.status} />
        <p>{t(`requestDetail.applicationInfo.${application.status}`)}</p>
        <Button variant="outline" to="/worker/applications">{t('requestDetail.seeApplications')}</Button>
      </aside>
    )
  }
  if (request.status !== 'open') {
    return (
      <aside className="card stack apply-card">
        <h3>{t('requestDetail.applyTitle')}</h3>
        <p>{t('requestDetail.closed')}</p>
      </aside>
    )
  }
  return (
    <aside className="card stack apply-card">
      <h3>{t('requestDetail.applyTitle')}</h3>
      <p><CheckCircle2 size={16} aria-hidden="true" />{t('requestDetail.applyPoint1')}</p>
      <p><CheckCircle2 size={16} aria-hidden="true" />{t('requestDetail.applyPoint2')}</p>
      <p><CheckCircle2 size={16} aria-hidden="true" />{t('requestDetail.applyPoint3')}</p>
      <FormAlert>{error}</FormAlert>
      <Button className="btn-block" onClick={apply} disabled={sending}><Send size={16} aria-hidden="true" />{sending ? t('common.sending') : t('requestDetail.apply')}</Button>
    </aside>
  )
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
  const [applied, setApplied] = useState(null)

  let content
  if (status === 'loading') content = <LoadingState />
  else if (status === 'error') content = <ErrorState error={error} onRetry={error?.status >= 500 || !error?.status ? retry : undefined} />
  else {
    const request = applied ? { ...data.request, my_application: { id: applied.id, status: applied.status } } : data.request
    content = (
      <div className="split">
        <section className="card stack">
          <div className="nearby-head">
            <h2><Wrench size={19} aria-hidden="true" />{tradeName(data.trades, request.trade_id)}</h2>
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
          {applied && <p className="flash" role="status"><CheckCircle2 size={18} aria-hidden="true" />{t('requestDetail.appliedNotice')}</p>}
          <ApplyCard request={request} onApplied={setApplied} />
          <p className="note"><Info size={18} aria-hidden="true" />{t('requestDetail.phoneNote')}</p>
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
