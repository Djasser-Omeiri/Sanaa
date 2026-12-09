import { useTranslation } from 'react-i18next'
import { Link, useOutletContext } from 'react-router-dom'
import { CheckCircle2, ClipboardList, Clock, PartyPopper, XCircle } from 'lucide-react'
import { listStaffRequests } from '../../api/requests.js'
import { listStaffPosts } from '../../api/workers.js'
import { Page } from '../../components/AppLayout.jsx'
import { EmptyState, ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { Button } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { loadTrades } from '../../hooks/useTrades.js'
import { PostSummary } from './PostSummary.jsx'
import { RequestSummary } from './RequestSummary.jsx'

const STATUSES = ['pending', 'approved', 'rejected']

// The client-request queue is a separate backend feature: if the server does not have it (404),
// the dashboard still shows the worker posts instead of failing as a whole.
const loadRequestLists = () => Promise.all(STATUSES.map((status) => listStaffRequests(status))).catch((error) => {
  if (error.status === 404) return null
  throw error
})

const loadHub = async () => {
  const [posts, requests, trades] = await Promise.all([
    Promise.all(STATUSES.map((status) => listStaffPosts(status))),
    loadRequestLists(),
    loadTrades(),
  ])
  const byStatus = (lists) => Object.fromEntries(STATUSES.map((status, index) => [status, lists[index]]))
  const none = { pending: [], approved: [], rejected: [] }
  return { posts: byStatus(posts), requests: requests ? byStatus(requests) : none, requestsAvailable: Boolean(requests), trades }
}

// The staff home: what waits in each queue (worker posts and client requests), the decisions taken,
// and the oldest items of both queues.
export default function StaffDashboard() {
  const { t } = useTranslation()
  const { me } = useOutletContext()
  const { status, data, error, retry } = useLoad(loadHub)
  const firstName = me?.full_name?.split(' ')[0] ?? ''

  let content
  if (status === 'loading') content = <LoadingState />
  else if (status === 'error') content = <ErrorState error={error} onRetry={retry} />
  else {
    const { posts, requests, requestsAvailable, trades } = data
    const stats = [
      [Clock, posts.pending.length, t('staff.stats.postsPending'), '/staff/pending', 'amber'],
      ...(requestsAvailable ? [[ClipboardList, requests.pending.length, t('staff.stats.requestsPending'), '/staff/requests', 'sky']] : []),
      [CheckCircle2, posts.approved.length + requests.approved.length, t('staff.stats.approved'), '/staff/history?filter=approved', 'green'],
      [XCircle, posts.rejected.length + requests.rejected.length, t('staff.stats.rejected'), '/staff/history?filter=rejected', 'red'],
    ]
    const nothingWaiting = posts.pending.length === 0 && requests.pending.length === 0
    content = (
      <>
        <div className={`stats-grid ${stats.length === 3 ? 'three' : ''}`}>
          {stats.map(([Icon, value, label, to, tone]) => (
            <Link key={label} className={`card stat stat-link tone-${tone}`} to={to}><Icon size={26} aria-hidden="true" /><strong>{value}</strong><span>{label}</span></Link>
          ))}
        </div>
        {nothingWaiting && <EmptyState icon={PartyPopper} title={t('staff.emptyTitle')} text={t('staff.allEmptyText')} />}
        {requests.pending.length > 0 && (
          <>
            <div className="section-heading">
              <h2>{t('staff.requests.oldest')}</h2>
              <Button variant="soft" to="/staff/requests">{t('staff.openQueue')}</Button>
            </div>
            <div className="stack">
              {requests.pending.slice(0, 3).map((request) => (
                <RequestSummary key={request.id} request={request} trades={trades} action={<Button to={`/staff/requests/${request.id}`}>{t('staff.review')}</Button>} />
              ))}
            </div>
          </>
        )}
        {posts.pending.length > 0 && (
          <>
            <div className="section-heading">
              <h2>{t('staff.oldest')}</h2>
              <Button variant="soft" to="/staff/pending">{t('staff.openQueue')}</Button>
            </div>
            <div className="stack">
              {posts.pending.slice(0, 3).map((post) => (
                <PostSummary key={post.id} post={post} action={<Button to={`/staff/pending/${post.id}`}>{t('staff.review')}</Button>} />
              ))}
            </div>
          </>
        )}
      </>
    )
  }

  return (
    <Page title={t('dashboard.title')} subtitle={t('staff.hubSubtitle')}>
      <div className="dash">
        <section className="banner solid"><div><h2 dir="auto">{t('dashboard.welcome', { name: firstName })}</h2><p>{t('staff.welcomeText')}</p></div></section>
        {content}
      </div>
    </Page>
  )
}
