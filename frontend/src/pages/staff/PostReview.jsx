import { useCallback } from 'react'
import { useLocation, useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Clock, Images } from 'lucide-react'
import { mediaUrl } from '../../api/client.js'
import { approvePost, listStaffPosts, rejectPost } from '../../api/workers.js'
import { Page } from '../../components/AppLayout.jsx'
import { ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { StatusBadge } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { formatDate } from '../../utils/format.js'
import { DecidedCard, DecisionCard } from './Decision.jsx'
import { findModerated } from './posts.js'

// One portfolio post with all its photos, and the decision panel (FP4).
export default function PostReview() {
  const { t, i18n } = useTranslation()
  const { id } = useParams()
  const fromHistory = useLocation().pathname.startsWith('/staff/history')
  const loader = useCallback(() => findModerated(listStaffPosts, id), [id])
  const { status, data: post, error, retry } = useLoad(loader)
  const back = fromHistory
    ? { to: '/staff/history', label: t('staff.backToHistory') }
    : { to: '/staff/pending', label: t('staff.backToQueue') }

  let content
  if (status === 'loading') content = <LoadingState />
  else if (status === 'error') content = <ErrorState error={error} onRetry={retry} />
  else if (!post) content = <ErrorState error={{ message: t('staff.notFound') }} />
  else {
    content = (
      <div className="split">
        <section className="card stack">
          <div className="nearby-head">
            <h2 dir="auto">{post.title}</h2>
            <StatusBadge status={post.moderation_status} />
          </div>
          <small className="meta-line">
            <span><Clock size={14} aria-hidden="true" />{t('staff.sentOn', { date: formatDate(post.updated_at, i18n.language) })}</span>
            <span><Images size={14} aria-hidden="true" />{t('staff.photoCount', { count: post.photos.length })}</span>
          </small>
          <p dir="auto" className="pre-line">{post.description}</p>
          <ul className="photo-grid staff-photos">
            {post.photos.map((photo, index) => (
              <li className="photo-tile" key={photo.id}>
                <a href={mediaUrl(photo.image)} target="_blank" rel="noreferrer" title={t('staff.openPhoto')}>
                  <img src={mediaUrl(photo.image)} alt={t('postForm.photoNumber', { number: index + 1 })} />
                </a>
              </li>
            ))}
          </ul>
          <p className="note">{t('staff.checkList')}</p>
        </section>
        {post.moderation_status === 'pending'
          ? (
            <DecisionCard
              onApprove={() => approvePost(post.id)}
              onReject={(reason) => rejectPost(post.id, reason)}
              doneTo="/staff/pending"
              notices={{ approve: 'staff.notices.approved', reject: 'staff.notices.rejected' }}
              hint={t('staff.decisionHint')}
              rejectHint={t('staff.rejectHint')}
              reasonRequired={t('staff.reasonRequired')}
              alreadyDecided={t('staff.alreadyDecided')}
              reasonPlaceholder={t('staff.reasonPlaceholder')}
            />
          )
          : <DecidedCard item={post} />}
      </div>
    )
  }

  return (
    <Page title={t('staff.reviewTitle')} subtitle={t('staff.reviewSubtitle')} back={back}>
      {content}
    </Page>
  )
}
