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
