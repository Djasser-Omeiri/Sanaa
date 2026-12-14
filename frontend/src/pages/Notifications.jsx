import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useOutletContext } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Bell, BellOff, CheckCheck, ChevronRight, CircleCheck, CircleX, ClipboardCheck, Send, Star } from 'lucide-react'
import { listNotifications, markAllNotificationsRead, markNotificationRead } from '../api/notifications.js'
import { Page } from '../components/AppLayout.jsx'
import { EmptyState, ErrorState, FormAlert, LoadingState } from '../components/StatusViews.jsx'
import { Button, Tabs } from '../components/ui.jsx'
import { useLoad } from '../hooks/useLoad.js'

// The five kinds of notification (the event names of section 5), each with its icon.
// The i18n key is the event name with "_" instead of ".": notifications.application_created...
const ICONS = {
  'application.created': Send,
  'application.confirmed': CircleCheck,
  'application.not_selected': CircleX,
  'request.completed': ClipboardCheck,
  'review.created': Star,
}

// Where a notification leads: the request, seen from the client's or the worker's side.
function requestLink(role, notification) {
  const id = notification.data?.request_id
  if (!id) return null
  return role === 'client' ? `/client/requests/${id}` : `/worker/nearby/${id}`
}

function formatWhen(value, language) {
  return new Intl.DateTimeFormat(language, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))
}

function NotificationItem({ notification, onOpen }) {
  const { t, i18n } = useTranslation()
  const Icon = ICONS[notification.kind] ?? Bell
  const key = `notifications.${notification.kind.replace('.', '_')}`
  const unread = !notification.read_at
  return (
    <li>
      <button type="button" className={`card notification-item ${unread ? 'unread' : ''}`} onClick={() => onOpen(notification)}>
        <span className={`notification-icon kind-${notification.kind.replace('.', '-')}`}><Icon size={20} aria-hidden="true" /></span>
        <span className="notification-body">
          <strong>{t(key, { defaultValue: t('notifications.unknown'), rating: notification.data?.rating })}</strong>
          <small>{formatWhen(notification.created_at, i18n.language)}{unread && <> · <span className="unread-label">{t('notifications.unread')}</span></>}</small>
        </span>
        <ChevronRight className="notification-chevron" size={18} aria-hidden="true" />
      </button>
    </li>
  )
}

export default function Notifications() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { role, unread, refreshUnread } = useOutletContext()
  const [filter, setFilter] = useState('all')
  const [actionError, setActionError] = useState(null)
  const [markingAll, setMarkingAll] = useState(false)

  const loader = useCallback(() => listNotifications({ unread: filter === 'unread' }), [filter])
  const { status, data, error, retry, reload } = useLoad(loader)

  // The list is the truth: when it arrives, the bell is asked again so both agree.
  useEffect(() => { if (status === 'ready') refreshUnread() }, [status, data, refreshUnread])

  // Opening a notification marks it as read, then goes to its request.
  const open = async (notification) => {
    if (!notification.read_at) {
      try { await markNotificationRead(notification.id) } catch { /* the link still opens */ }
      refreshUnread()
    }
    const to = requestLink(role, notification)
    if (to) navigate(to)
    else reload()
  }

  const markAll = async () => {
    setActionError(null)
    setMarkingAll(true)
    try {
      await markAllNotificationsRead()
      reload()
      refreshUnread()
    } catch (err) {
      setActionError(err.message)
    } finally {
      setMarkingAll(false)
    }
  }

  let content
  if (status === 'loading') content = <LoadingState />
  else if (status === 'error') content = <ErrorState error={error} onRetry={retry} />
  else if (data.results.length === 0) {
    content = filter === 'unread'
      ? <EmptyState icon={CheckCheck} title={t('notifications.allReadTitle')} text={t('notifications.allReadText')} />
      : <EmptyState icon={BellOff} title={t('notifications.emptyTitle')} text={t('notifications.emptyText')} />
  } else {
    content = (
      <ul className="notification-list">
        {data.results.map((n) => <NotificationItem key={n.id} notification={n} onOpen={open} />)}
      </ul>
    )
  }

  return (
    <Page
      title={t('notifications.title')}
      subtitle={t('notifications.subtitle')}
      actions={unread > 0 && (
        <Button variant="outline" onClick={markAll} disabled={markingAll}>
          <CheckCheck size={16} aria-hidden="true" />{t('notifications.markAll')}
        </Button>
      )}
    >
      <div className="stack">
        <Tabs value={filter} onChange={setFilter} options={[['all', t('notifications.filters.all')], ['unread', t('notifications.filters.unread')]]} />
        <FormAlert>{actionError}</FormAlert>
        {content}
      </div>
    </Page>
  )
}
