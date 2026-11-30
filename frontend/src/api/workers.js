// Worker profile and portfolio endpoints (backend tasks B1.1, B1.2 and B2.1), used by D2.1.
// With demo login (VITE_USE_MOCK_AUTH) the tokens are fake, so the same calls are answered locally.
import { USE_MOCK_AUTH } from './auth.js'
import { apiRequest, mediaUrl } from './client.js'
import * as mock from './mockWorkers.js'

const MAX_PAGE = 100 // the backend paginates with limit/offset, at most 100 per page

export function listTrades() {
  return USE_MOCK_AUTH ? mock.listTrades() : apiRequest('trades')
}

// The logged-in user (accounts module): the JWT carries only the id and roles, not the name.
export function getMe() {
  return USE_MOCK_AUTH ? mock.getMe() : apiRequest('me')
}

// GET workers/me/profile answers 404 until the worker creates the profile.
export async function getMyProfile() {
  try {
    return await (USE_MOCK_AUTH ? mock.getProfile() : apiRequest('workers/me/profile'))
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
  const body = profileBody(values)
  if (USE_MOCK_AUTH) return mock.saveProfile(body)
  return apiRequest('workers/me/profile', { method: create ? 'POST' : 'PATCH', body })
}

// All the worker's posts with their status and rejection reason, newest first.
export async function listMyPosts() {
  if (USE_MOCK_AUTH) return mock.listPosts()
  const posts = []
  for (let offset = 0; ; offset += MAX_PAGE) {
    const page = await apiRequest(`workers/me/posts?limit=${MAX_PAGE}&offset=${offset}`)
    posts.push(...page.results)
    if (!page.next) return posts
  }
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
  if (USE_MOCK_AUTH) return mock.createPost(values)
  return apiRequest('workers/me/posts', { method: 'POST', body: postForm(values) })
}

// Any edit sends the post back to pending. Sending photos replaces all of them (3 or more).
export function updatePost(values) {
  if (USE_MOCK_AUTH) return mock.updatePost(values)
  return apiRequest('workers/me/posts', { method: 'PATCH', body: postForm(values) })
}

export function photoUrl(photo) {
  return mediaUrl(photo?.image)
}
