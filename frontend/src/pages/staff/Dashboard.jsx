import { useTranslation } from 'react-i18next'
import { Link, useOutletContext } from 'react-router-dom'
import { CheckCircle2, Clock, PartyPopper, XCircle } from 'lucide-react'
import { listStaffPosts } from '../../api/workers.js'
import { Page } from '../../components/AppLayout.jsx'
import { EmptyState, ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { Button } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { PostSummary } from './PostSummary.jsx'

const loadHub = async () => {
  const [pending, approved, rejected] = await Promise.all(['pending', 'approved', 'rejected'].map(listStaffPosts))
  return { pending, approved, rejected }
}

// The staff home: how many posts wait, how many were decided, and the oldest posts of the queue (FP4).
export default function StaffDashboard() {
  const { t } = useTranslation()
  const { me } = useOutletContext()
  const { status, data, error, retry } = useLoad(loadHub)
  const firstName = me?.full_name?.split(' ')[0] ?? ''

  let content
  if (status === 'loading') content = <LoadingState />
  else if (status === 'error') content = <ErrorState error={error} onRetry={retry} />
  else {
    const stats = [
      [Clock, data.pending.length, t('staff.stats.pending'), '/staff/pending', 'amber'],
      [CheckCircle2, data.approved.length, t('staff.stats.approved'), '/staff/history?filter=approved', 'green'],
      [XCircle, data.rejected.length, t('staff.stats.rejected'), '/staff/history?filter=rejected', 'red'],
    ]
    content = (
      <>
        <div className="stats-grid three">
          {stats.map(([Icon, value, label, to, tone]) => (
            <Link key={label} className={`card stat stat-link tone-${tone}`} to={to}><Icon size={26} aria-hidden="true" /><strong>{value}</strong><span>{label}</span></Link>
          ))}
        </div>
        <div className="section-heading">
          <h2>{t('staff.oldest')}</h2>
          {data.pending.length > 0 && <Button variant="soft" to="/staff/pending">{t('staff.openQueue')}</Button>}
        </div>
        {data.pending.length === 0
          ? <EmptyState icon={PartyPopper} title={t('staff.emptyTitle')} text={t('staff.emptyText')} />
          : (
            <div className="stack">
              {data.pending.slice(0, 3).map((post) => (
                <PostSummary key={post.id} post={post} action={<Button to={`/staff/pending/${post.id}`}>{t('staff.review')}</Button>} />
              ))}
            </div>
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
