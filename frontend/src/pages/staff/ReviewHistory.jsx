import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router-dom'
import { History } from 'lucide-react'
import { listStaffPosts } from '../../api/workers.js'
import { Page } from '../../components/AppLayout.jsx'
import { EmptyState, ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { Button, Tabs } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { byDecisionDate, DECIDED } from './posts.js'
import { PostSummary } from './PostSummary.jsx'

const loadDecided = async () => byDecisionDate((await Promise.all(DECIDED.map(listStaffPosts))).flat())
const FILTERS = ['all', ...DECIDED]

// Posts that were already approved or rejected, latest decision first (FP4).
export default function ReviewHistory() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const filter = FILTERS.includes(params.get('filter')) ? params.get('filter') : 'all'
  const { status, data, error, retry } = useLoad(loadDecided)

  let content
  if (status === 'loading') content = <LoadingState />
  else if (status === 'error') content = <ErrorState error={error} onRetry={retry} />
  else {
    const count = (key) => (key === 'all' ? data.length : data.filter((post) => post.moderation_status === key).length)
    const shown = filter === 'all' ? data : data.filter((post) => post.moderation_status === filter)
    content = (
      <>
        <Tabs
          value={filter}
          onChange={(key) => setParams(key === 'all' ? {} : { filter: key }, { replace: true })}
          options={FILTERS.map((key) => [key, `${t(`staff.filters.${key}`)} (${count(key)})`])}
        />
        {shown.length === 0
          ? <EmptyState icon={History} title={t('staff.historyEmptyTitle')} text={t('staff.historyEmptyText')} />
          : (
            <div className="stack">
              {shown.map((post) => (
                <PostSummary key={post.id} post={post} showReason action={<Button variant="outline" to={`/staff/history/${post.id}`}>{t('staff.view')}</Button>} />
              ))}
            </div>
          )}
      </>
    )
  }

  return (
    <Page title={t('staff.historyTitle')} subtitle={t('staff.historySubtitle')}>
      {content}
    </Page>
  )
}
