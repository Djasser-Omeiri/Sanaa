import { useCallback, useEffect, useState } from 'react'
import { getUnreadCount } from '../api/notifications.js'

const POLL_MS = 30_000 // polling is enough for this project (task M4.4)

// The unread count of the connected user, asked again every 30 seconds while the tab is visible,
// and at once when the user comes back to the tab. `refresh` lets a page update it after an action.
export function useUnreadCount(enabled) {
  const [count, setCount] = useState(0)

  const refresh = useCallback(() => {
    if (!enabled) return
    getUnreadCount().then((data) => setCount(data.count), () => {}) // a failed poll keeps the last count
  }, [enabled])

  useEffect(() => {
    if (!enabled) return undefined
    refresh()
    const timer = setInterval(() => { if (!document.hidden) refresh() }, POLL_MS)
    const onVisible = () => { if (!document.hidden) refresh() }
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [enabled, refresh])

  return { count, refresh }
}
