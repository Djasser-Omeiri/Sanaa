import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Bell } from 'lucide-react'

// The bell of the app header, with the unread count; it opens the notifications page.
export function NotificationBell({ role, count }) {
  const { t, i18n } = useTranslation()
  const shown = count > 99 ? '99+' : new Intl.NumberFormat(i18n.language).format(count)
  const label = count > 0 ? t('notifications.bellUnread', { count }) : t('notifications.title')
  return (
    <Link className="notification-bell" to={`/${role}/notifications`} title={label} aria-label={label}>
      <Bell size={20} aria-hidden="true" />
      {count > 0 && <span className="bell-count" aria-hidden="true">{shown}</span>}
    </Link>
  )
}
