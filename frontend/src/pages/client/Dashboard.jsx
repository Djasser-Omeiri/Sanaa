import { useTranslation } from 'react-i18next'
import { Link, useOutletContext } from 'react-router-dom'
import { CheckCircle2, ClipboardList, Clock, FilePlus, Hourglass, Search } from 'lucide-react'
import { listMyRequests } from '../../api/requests.js'
import { Page } from '../../components/AppLayout.jsx'
import { EmptyState, ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { Button } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { loadTrades } from '../../hooks/useTrades.js'
import { stageOf } from '../../utils/moderation.js'
import { RequestCard } from './MyRequests.jsx'

// The client's home: the three main actions, their requests by status and the latest ones.
const loadHome = async () => {
  const [requests, trades] = await Promise.all([listMyRequests(), loadTrades()])
  return { requests, trades }
}

const ACTIONS = [
  [Search, 'clientHome.findTitle', 'clientHome.findText', '/client/workers', 'blue'],
  [FilePlus, 'clientHome.postTitle', 'clientHome.postText', '/client/requests/new', 'deep'],
  [ClipboardList, 'clientHome.requestsTitle', 'clientHome.requestsText', '/client/requests', 'sky'],
]

export default function ClientDashboard() {
  const { t } = useTranslation()
  const { me } = useOutletContext()
  const { status, data, error, retry } = useLoad(loadHome)
  const firstName = me?.full_name?.split(' ')[0] ?? ''

  let recent
  if (status === 'loading') recent = <LoadingState />
  else if (status === 'error') recent = <ErrorState error={error} onRetry={retry} />
  else {
    const count = (...stages) => data.requests.filter((r) => stages.includes(stageOf(r))).length
    const stats = [
      [Hourglass, count('pending', 'rejected'), t('clientHome.inReview'), 'amber'],
      [Clock, count('open'), t('clientHome.open'), 'blue'],
      [CheckCircle2, count('worker_confirmed'), t('clientHome.confirmed'), 'green'],
      [ClipboardList, count('completed'), t('clientHome.completed'), 'navy'],
    ]
    recent = (
      <>
        <div className="stats-grid">
          {stats.map(([Icon, value, label, tone]) => (
            <Link key={label} className={`card stat stat-link tone-${tone}`} to="/client/requests"><Icon size={26} aria-hidden="true" /><strong>{value}</strong><span>{label}</span></Link>
          ))}
        </div>
        <div className="section-heading"><h2>{t('clientHome.latest')}</h2>{data.requests.length > 0 && <Button variant="soft" to="/client/requests">{t('dashboard.viewAll')}</Button>}</div>
        {data.requests.length === 0
          ? <EmptyState icon={ClipboardList} title={t('myRequests.emptyTitle')} text={t('myRequests.emptyText')} action={<Button to="/client/requests/new"><FilePlus size={18} aria-hidden="true" />{t('myRequests.post')}</Button>} />
          : <div className="request-grid">{data.requests.slice(0, 3).map((request) => <RequestCard key={request.id} request={request} trades={data.trades} />)}</div>}
      </>
    )
  }

  return (
    <Page title={t('dashboard.title')} subtitle={t('clientHome.subtitle')}>
      <div className="dash">
      <section className="banner"><div><h2 dir="auto">{t('dashboard.welcome', { name: firstName })}</h2><p>{t('clientHome.welcomeText')}</p></div></section>
      <div className="action-grid">
        {ACTIONS.map(([Icon, title, text, to, tone]) => (
          <Link key={to} className={`card action-tile tone-${tone}`} to={to}>
            <span className="action-icon"><Icon size={24} aria-hidden="true" /></span>
            <span><b>{t(title)}</b><small>{t(text)}</small></span>
          </Link>
        ))}
      </div>
      {recent}
      </div>
    </Page>
  )
}
