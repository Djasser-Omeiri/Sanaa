import { apiRequest, listAll } from './client.js'

// Reviews module (backend task B3.3).

// Only the owner of a completed request, once: rating 1 to 5, optional comment (FP10).
export function createReview(requestId, { rating, comment }) {
  return apiRequest(`requests/${requestId}/review`, { method: 'POST', body: { rating, comment: comment.trim() } })
}

// Reviews of a worker, newest first. `profileId` is the worker profile id (as in workers/{id}).
export function listWorkerReviews(profileId) {
  return listAll(`workers/${profileId}/reviews`)
}

// The request detail does not say yet whether the owner already reviewed it, so the browser
// remembers it after a review is sent (or when the backend answers "already reviewed").
const REVIEWED_KEY = 'sanaa.reviewedRequests'

export function wasReviewed(requestId) {
  try {
    return (JSON.parse(localStorage.getItem(REVIEWED_KEY)) ?? []).includes(Number(requestId))
  } catch {
    return false
  }
}

export function rememberReviewed(requestId) {
  const ids = new Set(JSON.parse(localStorage.getItem(REVIEWED_KEY) ?? '[]'))
  ids.add(Number(requestId))
  localStorage.setItem(REVIEWED_KEY, JSON.stringify([...ids]))
}
