import { useTranslation } from 'react-i18next'
import { Clock, Images } from 'lucide-react'
import { mediaUrl } from '../../api/client.js'
import { StatusBadge } from '../../components/ui.jsx'
import { formatDate } from '../../utils/format.js'

// One portfolio post in a staff list: cover photo, title, short description, photo count and date.
// Staff never see a phone number or a position (FC2): the post output has none.
export function PostSummary({ post, action, showReason = false }) {
  const { t, i18n } = useTranslation()
  const cover = post.photos[0]
  const decided = post.moderation_status !== 'pending'
  return (
    <article className="card staff-post">
      <div className="staff-post-cover">
        {cover ? <img src={mediaUrl(cover.image)} alt="" loading="lazy" /> : <Images size={26} aria-hidden="true" />}
      </div>
      <div className="staff-post-body">
        <div className="nearby-head">
          <h3 dir="auto">{post.title}</h3>
          <StatusBadge status={post.moderation_status} />
        </div>
        <p className="clamp-2" dir="auto">{post.description}</p>
        <small className="meta-line">
          <span><Images size={14} aria-hidden="true" />{t('staff.photoCount', { count: post.photos.length })}</span>
          <span>
            <Clock size={14} aria-hidden="true" />
            {decided
              ? t('staff.decidedOn', { date: formatDate(post.reviewed_at, i18n.language) })
              : t('staff.sentOn', { date: formatDate(post.updated_at, i18n.language) })}
          </span>
        </small>
        {showReason && post.rejection_reason && <p className="staff-reason"><b>{t('staff.reason')}</b> <bdi>{post.rejection_reason}</bdi></p>}
      </div>
      {action && <div className="staff-post-action">{action}</div>}
    </article>
  )
}
