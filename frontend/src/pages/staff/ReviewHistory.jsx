import { useCallback } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router-dom'
import { History } from 'lucide-react'
import { listStaffRequests } from '../../api/requests.js'
import { listStaffPosts } from '../../api/workers.js'
import { Page } from '../../components/AppLayout.jsx'
import { EmptyState, ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { Button, Tabs } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { loadTrades } from '../../hooks/useTrades.js'
import { byDecisionDate, DECIDED } from './posts.js'
import { PostSummary } from './PostSummary.jsx'
import { RequestSummary } from './RequestSummary.jsx'

const KINDS = ['posts', 'requests']
const FILTERS = ['all', ...DECIDED]
const LIST = { posts: listStaffPosts, requests: listStaffRequests }

// Worker posts or client requests that were already approved or rejected, latest decision first.
// ?kind=posts|requests and ?filter=all|approved|rejected keep the choice in the URL.
export default function ReviewHistory() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const kind = KINDS.includes(params.get('kind')) ? params.get('kind') : 'posts'
  const filter = FILTERS.includes(params.get('filter')) ? params.get('filter') : 'all'
  const loader = useCallback(async () => {
    const [items, trades] = await Promise.all([
      Promise.all(DECIDED.map((status) => LIST[kind](status))).then((lists) => byDecisionDate(lists.flat())),
      kind === 'requests' ? loadTrades() : [],
    ])
    return { kind, items, trades }
  }, [kind])
  const { status, data, error, retry } = useLoad(loader)

  const choose = (next) => {
    const query = {}
    if (next.kind !== 'posts') query.kind = next.kind
    if (next.filter !== 'all') query.filter = next.filter
    setParams(query, { replace: true })
  }

  let content
  // data.kind !== kind: the other list is still loading after a switch
  if (status === 'loading' || (status === 'ready' && data.kind !== kind)) content = <LoadingState />
  else if (status === 'error') content = <ErrorState error={error} onRetry={retry} />
  else {
    const { items, trades } = data
    const count = (key) => (key === 'all' ? items.length : items.filter((item) => item.moderation_status === key).length)
    const shown = filter === 'all' ? items : items.filter((item) => item.moderation_status === filter)
    content = (
      <>
        <Tabs
          value={filter}
          onChange={(key) => choose({ kind, filter: key })}
          options={FILTERS.map((key) => [key, `${t(`staff.filters.${key}`)} (${count(key)})`])}
        />
        {shown.length === 0
          ? <EmptyState icon={History} title={t('staff.historyEmptyTitle')} text={t(kind === 'posts' ? 'staff.historyEmptyText' : 'staff.requests.historyEmptyText')} />
          : (
            <div className="stack">
              {kind === 'posts'
                ? shown.map((post) => (
                  <PostSummary key={post.id} post={post} showReason action={<Button variant="outline" to={`/staff/history/${post.id}`}>{t('staff.view')}</Button>} />
                ))
                : shown.map((request) => (
                  <RequestSummary key={request.id} request={request} trades={trades} showReason action={<Button variant="outline" to={`/staff/history/requests/${request.id}`}>{t('staff.view')}</Button>} />
                ))}
            </div>
          )}
      </>
    )
  }

  return (
    <Page title={t('staff.historyTitle')} subtitle={t('staff.historySubtitle')}>
      <div className="kind-switch">
        <Tabs value={kind} onChange={(key) => choose({ kind: key, filter: 'all' })} options={KINDS.map((key) => [key, t(`staff.kinds.${key}`)])} />
      </div>
      {content}
    </Page>
  )
}
