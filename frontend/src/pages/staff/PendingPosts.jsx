import { useTranslation } from 'react-i18next'
import { CheckCircle2, PartyPopper } from 'lucide-react'
import { listStaffPosts } from '../../api/workers.js'
import { Page } from '../../components/AppLayout.jsx'
import { EmptyState, ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { Button } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { useNotice } from '../../hooks/useNotice.js'
import { PostSummary } from './PostSummary.jsx'

const loadPending = () => listStaffPosts('pending')

// The moderation queue: every pending portfolio post, oldest first (FP4, backend B2.2).
export default function PendingPosts() {
  const { t } = useTranslation()
  const { status, data, error, retry } = useLoad(loadPending)
  const notice = useNotice() // "Post approved" / "Post rejected" after a decision

  let content
  if (status === 'loading') content = <LoadingState />
  else if (status === 'error') content = <ErrorState error={error} onRetry={retry} />
  else if (data.length === 0) content = <EmptyState icon={PartyPopper} title={t('staff.emptyTitle')} text={t('staff.emptyText')} action={<Button variant="soft" to="/staff/history">{t('staff.seeHistory')}</Button>} />
  else {
    content = (
      <>
        <p className="muted queue-count">{t('staff.queueCount', { count: data.length })}</p>
        <div className="stack">
          {data.map((post) => <PostSummary key={post.id} post={post} action={<Button to={`/staff/pending/${post.id}`}>{t('staff.review')}</Button>} />)}
        </div>
      </>
    )
  }

  return (
    <Page title={t('staff.pendingTitle')} subtitle={t('staff.pendingSubtitle')}>
      {notice && <p className="flash" role="status"><CheckCircle2 size={18} aria-hidden="true" />{t(notice)}</p>}
      {content}
    </Page>
  )
}
