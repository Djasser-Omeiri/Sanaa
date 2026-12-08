import { useTranslation } from 'react-i18next'
import { CheckCircle2, PartyPopper } from 'lucide-react'
import { listStaffRequests } from '../../api/requests.js'
import { Page } from '../../components/AppLayout.jsx'
import { EmptyState, ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { Button } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { useNotice } from '../../hooks/useNotice.js'
import { loadTrades } from '../../hooks/useTrades.js'
import { RequestSummary } from './RequestSummary.jsx'

const loadQueue = async () => {
  const [requests, trades] = await Promise.all([listStaffRequests('pending'), loadTrades()])
  return { requests, trades }
}

// Client requests waiting for a decision, oldest first. Workers only see approved requests.
export default function RequestQueue() {
  const { t } = useTranslation()
  const { status, data, error, retry } = useLoad(loadQueue)
  const notice = useNotice() // "Request approved" / "Request rejected" after a decision

  let content
  if (status === 'loading') content = <LoadingState />
  else if (status === 'error') content = <ErrorState error={error} onRetry={retry} />
  else if (data.requests.length === 0) {
    content = <EmptyState icon={PartyPopper} title={t('staff.emptyTitle')} text={t('staff.requests.emptyText')} action={<Button variant="soft" to="/staff/history?kind=requests">{t('staff.seeHistory')}</Button>} />
  } else {
    content = (
      <>
        <p className="muted queue-count">{t('staff.requests.queueCount', { count: data.requests.length })}</p>
        <div className="stack">
          {data.requests.map((request) => (
            <RequestSummary key={request.id} request={request} trades={data.trades} action={<Button to={`/staff/requests/${request.id}`}>{t('staff.review')}</Button>} />
          ))}
        </div>
      </>
    )
  }

  return (
    <Page title={t('staff.requests.queueTitle')} subtitle={t('staff.requests.queueSubtitle')}>
      {notice && <p className="flash" role="status"><CheckCircle2 size={18} aria-hidden="true" />{t(notice)}</p>}
      {content}
    </Page>
  )
}
