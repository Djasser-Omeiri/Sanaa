// Workers module: the worker's own profile and portfolio posts (backend tasks B1.1, B1.2 and B2.1).
import { apiRequest, listAll, mediaUrl } from './client.js'

export function listTrades() {
  return apiRequest('trades') // [{ id, name }]
}

// GET workers/me/profile answers 404 until the worker creates the profile.
export async function getMyProfile() {
  try {
    return await apiRequest('workers/me/profile')
  } catch (error) {
    if (error.status === 404) return null
    throw error
  }
}

// Form values -> request body. Coordinates are decimals with at most 6 places (max_digits=9).
function profileBody({ bio, tradeIds, latitude, longitude, radiusKm }) {
  return {
    bio: bio.trim(),
    trade_ids: tradeIds,
    base_latitude: Number(latitude).toFixed(6),
    base_longitude: Number(longitude).toFixed(6),
    search_radius_km: radiusKm,
  }
}

// The profile is created once (POST), then edited (PATCH).
export function saveMyProfile(values, { create }) {
  return apiRequest('workers/me/profile', { method: create ? 'POST' : 'PATCH', body: profileBody(values) })
}

// All the worker's posts with their status and rejection reason, newest first.
export function listMyPosts() {
  return listAll('workers/me/posts')
}

function postForm({ postId, title, description, photos }) {
  const form = new FormData()
  if (postId) form.append('post_id', String(postId))
  form.append('title', title.trim())
  form.append('description', description.trim())
  photos?.forEach((file) => form.append('photos', file))
  return form
}

// New posts start pending; staff approve or reject them (B2.2).
export function createPost(values) {
  return apiRequest('workers/me/posts', { method: 'POST', body: postForm(values) })
}

// Any edit sends the post back to pending. Sending photos replaces all of them (3 or more).
export function updatePost(values) {
  return apiRequest('workers/me/posts', { method: 'PATCH', body: postForm(values) })
}

// Search (B2.3, clients only): workers of a trade inside the radius around the client, closest first.
// Only workers with at least one approved post are returned.
export function searchWorkers({ tradeId, latitude, longitude, radiusKm }) {
  const query = new URLSearchParams({
    trade: String(tradeId),
    lat: Number(latitude).toFixed(6),
    lng: Number(longitude).toFixed(6),
    radius_km: String(radiusKm),
  })
  return listAll(`workers?${query}`)
}

// Public worker page (B3.2): profile, trades, score and approved posts. `profileId` is the profile id.
export function getPublicProfile(profileId) {
  return apiRequest(`workers/${profileId}`)
}

export function photoUrl(photo) {
  return mediaUrl(photo?.image)
}

// ---- staff moderation (B2.2, screens E3.1) ----

// Posts by moderation status: "pending" (oldest first), "approved" or "rejected" (latest decision first).
export function listStaffPosts(status = 'pending') {
  return apiRequest(`staff/posts?status=${status}`)
}

// Only pending posts can be decided (409 otherwise).
export function approvePost(postId) {
  return apiRequest(`staff/posts/${postId}/approve`, { method: 'POST' })
}

// The reason is required; the worker sees it and can edit and resubmit the post.
export function rejectPost(postId, reason) {
  return apiRequest(`staff/posts/${postId}/reject`, { method: 'POST', body: { rejection_reason: reason.trim() } })
}
