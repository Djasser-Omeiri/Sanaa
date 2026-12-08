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

// Has the client already rated this request? The backend answers 404 while there is no review.
// It works from any device (the owner only). A failure other than 404 is not hidden: it is thrown.
export async function getRequestReview(requestId) {
  try {
    return await apiRequest(`requests/${requestId}/review`)
  } catch (err) {
    if (err.status === 404) return null
    throw err
  }
}
