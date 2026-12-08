// Staff lists load the items of one or more moderation statuses (GET staff/posts?status= for worker
// posts, GET staff/requests?status= for client requests).
export const DECIDED = ['approved', 'rejected']

// The latest decisions first, whatever their status.
export function byDecisionDate(items) {
  return [...items].sort((a, b) => new Date(b.reviewed_at) - new Date(a.reviewed_at))
}

// There is no "one item" staff endpoint: look in the queue first, then in the decided items.
export async function findModerated(listByStatus, id) {
  const itemId = Number(id)
  const inQueue = (await listByStatus('pending')).find((item) => item.id === itemId)
  if (inQueue) return inQueue
  const decided = (await Promise.all(DECIDED.map((status) => listByStatus(status)))).flat()
  return decided.find((item) => item.id === itemId) ?? null
}
