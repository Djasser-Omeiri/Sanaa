// Every staff list loads the posts of one or more moderation statuses (B2.2: GET staff/posts?status=).
export const DECIDED = ['approved', 'rejected']

// The latest decisions first, whatever their status.
export function byDecisionDate(posts) {
  return [...posts].sort((a, b) => new Date(b.reviewed_at) - new Date(a.reviewed_at))
}
