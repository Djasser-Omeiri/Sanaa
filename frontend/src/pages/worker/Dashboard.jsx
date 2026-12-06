import { useTranslation } from 'react-i18next'
import { Link, useOutletContext } from 'react-router-dom'
import { CheckCircle2, ClipboardList, Clock, Send, UserRound } from 'lucide-react'
import { listMyApplications, listNearbyRequests } from '../../api/requests.js'
import { getMyProfile, listMyPosts } from '../../api/workers.js'
import { Page } from '../../components/AppLayout.jsx'
import { EmptyState, ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { Button } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { loadTrades } from '../../hooks/useTrades.js'
import { NearbyCard } from './NearbyRequests.jsx'

// The worker's home: real numbers from the profile, nearby requests, applications and posts.
const loadDashboard = async () => {
  const profile = await getMyProfile()
  if (!profile) return { profile: null }
  const [nearby, applications, posts, trades] = await Promise.all([listNearbyRequests(), listMyApplications(), listMyPosts(), loadTrades()])
  return { profile, nearby, applications, posts, trades }
}

export default function WorkerDashboard() {
  const { t } = useTranslation()
  const { me } = useOutletContext()
  const { status, data, error, retry } = useLoad(loadDashboard)
  const firstName = me?.full_name?.split(' ')[0] ?? ''

  let content
  if (status === 'loading') content = <LoadingState />
  else if (status === 'error') content = <ErrorState error={error} onRetry={retry} />
  else if (!data.profile) {
    content = <EmptyState icon={UserRound} title={t('profile.createTitle')} text={t('profile.createText')} action={<Button to="/worker/profile/create">{t('profile.createButton')}</Button>} />
  } else {
    const count = (status) => data.applications.filter((a) => a.status === status).length
    const stats = [
      [ClipboardList, data.nearby.length, t('dashboard.nearby'), '/worker/nearby', 'blue'],
      [Send, count('applied'), t('dashboard.waiting'), '/worker/applications', 'amber'],
      [CheckCircle2, count('confirmed'), t('dashboard.confirmed'), '/worker/applications', 'green'],
      [Clock, data.posts.filter((p) => p.moderation_status === 'pending').length, t('dashboard.postsPending'), '/worker/profile', 'sky'],
    ]
    content = (
      <>
        <div className="stats-grid">
          {stats.map(([Icon, value, label, to, tone]) => (
            <Link key={label} className={`card stat stat-link tone-${tone}`} to={to}><Icon size={28} aria-hidden="true" /><strong>{value}</strong><span>{label}</span></Link>
          ))}
        </div>
        <div className="section-heading"><h2>{t('dashboard.latestNearby')}</h2><Button variant="soft" to="/worker/nearby">{t('dashboard.viewAll')}</Button></div>
        {data.nearby.length === 0
          ? <EmptyState icon={ClipboardList} title={t('nearby.emptyTitle')} text={t('nearby.emptyText')} />
          : <div className="grid-2">{data.nearby.slice(0, 4).map((request) => <NearbyCard key={request.id} request={request} trades={data.trades} />)}</div>}
      </>
    )
  }

  return (
    <Page title={t('dashboard.title')} subtitle={t('dashboard.workerSubtitle')}>
      <div className="dash">
      <section className="banner solid"><div><h2 dir="auto">{t('dashboard.welcome', { name: firstName })}</h2><p>{t('dashboard.workerWelcomeText')}</p></div></section>
      {content}
      </div>
    </Page>
  )
}
