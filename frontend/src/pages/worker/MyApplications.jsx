import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Clock, MapPin, Search, Send, Wrench } from 'lucide-react'
import { listMyApplications } from '../../api/requests.js'
import { Page } from '../../components/AppLayout.jsx'
import { EmptyState, ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { Button, StatusBadge, Tabs } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { loadTrades, tradeName } from '../../hooks/useTrades.js'
import { formatDate } from '../../utils/format.js'

const FILTERS = ['all', 'applied', 'confirmed', 'not_selected']

// GET applications/mine (C2.4): each application with its status and a short view of the request.
const loadApplications = async () => {
  const [applications, trades] = await Promise.all([listMyApplications(), loadTrades()])
  return { applications, trades }
}

function ApplicationCard({ application, trades }) {
  const { t, i18n } = useTranslation()
  return (
    <article className={`card application-card app-${application.status}`}>
      <div className="nearby-head">
        <h3><Wrench size={17} aria-hidden="true" />{tradeName(trades, application.request_trade_id)}</h3>
        <span className="chip-row"><StatusBadge status={application.status} /></span>
      </div>
      <p className="clamp-3" dir="auto">{application.request_description}</p>
      <small className="meta-line">
        <span><MapPin size={14} aria-hidden="true" /><span dir="auto">{application.request_general_area}</span></span>
        <span><Clock size={14} aria-hidden="true" />{t('applications.appliedOn', { date: formatDate(application.created_at, i18n.language) })}</span>
        <span>{t('applications.requestStatus')} <StatusBadge status={application.request_status} /></span>
      </small>
      <p className={`status-line status-${application.status}`}>{t(`requestDetail.applicationInfo.${application.status}`)}</p>
      <Button variant="outline" to={`/worker/nearby/${application.request_id}`}>{t('nearby.view')}</Button>
    </article>
  )
}

export default function MyApplications() {
  const { t } = useTranslation()
  const { status, data, error, retry } = useLoad(loadApplications)
  const [filter, setFilter] = useState('all')

  let content
  if (status === 'loading') content = <LoadingState />
  else if (status === 'error') content = <ErrorState error={error} onRetry={retry} />
  else if (data.applications.length === 0) {
    content = (
      <EmptyState
        icon={Send}
        title={t('applications.emptyTitle')}
        text={t('applications.emptyText')}
        action={<Button to="/worker/nearby"><Search size={16} aria-hidden="true" />{t('applications.findRequests')}</Button>}
      />
    )
  } else {
    const counts = Object.fromEntries(FILTERS.map((key) => [key, data.applications.filter((a) => key === 'all' || a.status === key).length]))
    const shown = data.applications.filter((a) => filter === 'all' || a.status === filter)
    content = (
      <>
        <Tabs value={filter} onChange={setFilter} options={FILTERS.map((key) => [key, `${t(`applications.filters.${key}`)} (${counts[key]})`])} />
        {shown.length === 0
          ? <EmptyState icon={Send} title={t('common.nothingTitle')} text={t('applications.nothingText')} />
          : <div className="stack">{shown.map((a) => <ApplicationCard key={a.id} application={a} trades={data.trades} />)}</div>}
      </>
    )
  }

  return (
    <Page title={t('applications.title')} subtitle={t('applications.subtitle')}>
      {content}
    </Page>
  )
}
