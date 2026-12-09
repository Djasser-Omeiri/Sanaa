import { useTranslation } from 'react-i18next'
import { Clock, Images, MapPin, Wrench } from 'lucide-react'
import { mediaUrl } from '../../api/client.js'
import { StatusBadge } from '../../components/ui.jsx'
import { tradeName } from '../../hooks/useTrades.js'
import { formatDate } from '../../utils/format.js'

// One client request in a staff list: first photo, trade, description, general area and date.
// Staff never get the exact location or the client's phone (FC2), so neither is shown.
export function RequestSummary({ request, trades, action, showReason = false }) {
  const { t, i18n } = useTranslation()
  const cover = request.photos[0]
  const decided = request.moderation_status !== 'pending'
  return (
    <article className="card staff-post">
      <div className="staff-post-cover">
        {cover ? <img src={mediaUrl(cover.image)} alt="" loading="lazy" /> : <Wrench size={26} aria-hidden="true" />}
      </div>
      <div className="staff-post-body">
        <div className="nearby-head">
          <h3>{tradeName(trades, request.trade_id)}</h3>
          <StatusBadge status={request.moderation_status} />
        </div>
        <p className="clamp-2" dir="auto">{request.description}</p>
        <small className="meta-line">
          <span><MapPin size={14} aria-hidden="true" /><span dir="auto">{request.general_area}</span></span>
          {request.photos.length > 0 && <span><Images size={14} aria-hidden="true" />{t('staff.photoCount', { count: request.photos.length })}</span>}
          <span>
            <Clock size={14} aria-hidden="true" />
            {decided
              ? t('staff.decidedOn', { date: formatDate(request.reviewed_at, i18n.language) })
              : t('staff.sentOn', { date: formatDate(request.updated_at ?? request.created_at, i18n.language) })}
          </span>
        </small>
        {showReason && request.rejection_reason && <p className="staff-reason"><b>{t('staff.reason')}</b> <bdi>{request.rejection_reason}</bdi></p>}
      </div>
      {action && <div className="staff-post-action">{action}</div>}
    </article>
  )
}
