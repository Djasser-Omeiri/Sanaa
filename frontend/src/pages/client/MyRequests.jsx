import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Camera, ClipboardList, Clock, MapPin, Pencil, Plus, Wrench } from 'lucide-react'
import { listMyRequests } from '../../api/requests.js'
import { Page } from '../../components/AppLayout.jsx'
import { EmptyState, ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { Button, RequestBadge, Tabs } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { loadTrades, tradeName } from '../../hooks/useTrades.js'
import { formatDate } from '../../utils/format.js'
import { canEditRequest, stageOf } from '../../utils/moderation.js'

// "in_review" groups the requests waiting for the staff and the rejected ones (request moderation).
const FILTERS = ['all', 'in_review', 'open', 'worker_confirmed', 'completed']
const inFilter = (request, key) => key === 'all' || (key === 'in_review' ? ['pending', 'rejected'] : [key]).includes(stageOf(request))

// GET requests/mine (C1.2): the client's own requests, newest first.
const loadRequests = async () => {
  const [requests, trades] = await Promise.all([listMyRequests(), loadTrades()])
  return { requests, trades }
}

export function RequestCard({ request, trades }) {
  const { t, i18n } = useTranslation()
  const stage = stageOf(request)
  return (
    <article className={`card request-card stage-${stage}`}>
      <div className="nearby-head">
        <h3><Wrench size={17} aria-hidden="true" />{tradeName(trades, request.trade_id)}</h3>
        <RequestBadge request={request} />
      </div>
      <p className="clamp-3" dir="auto">{request.description}</p>
      <small className="meta-line">
        <span><MapPin size={14} aria-hidden="true" /><span dir="auto">{request.general_area}</span></span>
        <span><Clock size={14} aria-hidden="true" />{formatDate(request.created_at, i18n.language)}</span>
        {request.photos.length > 0 && <span><Camera size={14} aria-hidden="true" />{t('profile.photoCount', { count: request.photos.length })}</span>}
      </small>
      <p className={`status-line request-status-${stage}`}>{t(`myRequests.statusInfo.${stage}`)}</p>
      {stage === 'rejected' && request.rejection_reason && <p className="staff-reason"><b>{t('requestModeration.reason')}</b> <bdi>{request.rejection_reason}</bdi></p>}
      <div className="request-card-actions">
        {canEditRequest(request) && (
          <Button variant={stage === 'rejected' ? 'primary' : 'soft'} to={`/client/requests/${request.id}/edit`}>
            <Pencil size={16} aria-hidden="true" />{stage === 'rejected' ? t('requestModeration.editResend') : t('requestModeration.edit')}
          </Button>
        )}
        <Button variant="outline" to={`/client/requests/${request.id}`}>{t('myRequests.view')}</Button>
      </div>
    </article>
  )
}

export default function MyRequests() {
  const { t } = useTranslation()
  const { status, data, error, retry } = useLoad(loadRequests)
  const [filter, setFilter] = useState('all')

  let content
  if (status === 'loading') content = <LoadingState />
  else if (status === 'error') content = <ErrorState error={error} onRetry={retry} />
  else if (data.requests.length === 0) {
    content = (
      <EmptyState
        icon={ClipboardList}
        title={t('myRequests.emptyTitle')}
        text={t('myRequests.emptyText')}
        action={<Button to="/client/requests/new"><Plus size={18} aria-hidden="true" />{t('myRequests.post')}</Button>}
      />
    )
  } else {
    const counts = Object.fromEntries(FILTERS.map((key) => [key, data.requests.filter((r) => inFilter(r, key)).length]))
    const shown = data.requests.filter((r) => inFilter(r, filter))
    content = (
      <>
        <Tabs value={filter} onChange={setFilter} options={FILTERS.map((key) => [key, `${t(`myRequests.filters.${key}`)} (${counts[key]})`])} />
        {shown.length === 0
          ? <EmptyState icon={ClipboardList} title={t('common.nothingTitle')} text={t('myRequests.nothingText')} />
          : <div className="request-grid">{shown.map((request) => <RequestCard key={request.id} request={request} trades={data.trades} />)}</div>}
      </>
    )
  }

  return (
    <Page
      title={t('myRequests.title')}
      subtitle={t('myRequests.subtitle')}
      actions={status === 'ready' && data.requests.length > 0 && <Button to="/client/requests/new"><Plus size={18} aria-hidden="true" />{t('myRequests.post')}</Button>}
    >
      {content}
    </Page>
  )
}
