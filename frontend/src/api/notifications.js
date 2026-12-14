import { apiRequest } from './client.js'

// Notification service (task M4.3), reached through Traefik like every other call.
// A notification is { id, kind, data, created_at, read_at }: kind is the event name
// (application.created, ...) and data its ids, so the text is written here in the user's language.

// The newest notifications first (one page). `unread` keeps only the unread ones.
export function listNotifications({ unread = false, limit = 50 } = {}) {
  return apiRequest(`notifications?limit=${limit}${unread ? '&unread=true' : ''}`)
}

// { count } for the bell.
export function getUnreadCount() {
  return apiRequest('notifications/unread-count')
}

// Marks one notification as read; doing it again changes nothing.
export function markNotificationRead(id) {
  return apiRequest(`notifications/${id}/read`, { method: 'POST' })
}

// Marks every unread notification of the user as read: { updated }.
export function markAllNotificationsRead() {
  return apiRequest('notifications/read-all', { method: 'POST' })
}
