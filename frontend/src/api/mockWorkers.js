// Demo-mode stand-in for the workers endpoints, in the same shapes as the real API.
// Data lives in memory per demo user and resets when the page reloads.
import { ApiError } from './client.js'
import { decodeJwt } from '../auth/jwt.js'
import { getTokens } from '../auth/tokenStorage.js'

const TRADES = ['Carpenter', 'Electrician', 'Mason', 'Painter', 'Plumber'].map((name, index) => ({ id: index + 1, name }))
const DEMO_WORKER_ID = 2 // worker@sanaa.dz in mockAuth.js
const stores = new Map()

const wait = () => new Promise((resolve) => setTimeout(resolve, 300))
const currentUser = () => decodeJwt(getTokens().access ?? '') ?? {}
const placeholders = (count) => Array.from({ length: count }, (_, index) => ({ id: index + 1, image: null }))

function demoData() {
  const post = (id, title, description, moderation_status, photoCount, rejection_reason = '') =>
    ({ id, title, description, moderation_status, rejection_reason, photos: placeholders(photoCount) })
  return {
    profile: {
      id: 1,
      user_id: DEMO_WORKER_ID,
      bio: 'Plumber with 8 years of experience in homes and small businesses. Leaks, installations and bathroom renovations.',
      base_latitude: '36.721300',
      base_longitude: '3.187600',
      search_radius_km: 15,
      trades: [TRADES[4]],
    },
    posts: [
      post(4, 'Shower mixer installation', 'Fitted a thermostatic shower mixer and sealed the wall.', 'approved', 5),
      post(3, 'Water heater repair', 'Replaced the valve and fixed a leak on a wall-mounted heater.', 'rejected', 3, 'Photos are too dark. Please add clearer photos of the finished work.'),
      post(2, 'Kitchen sink replacement', 'Removed an old sink and fitted a new one with a mixer tap.', 'pending', 3),
      post(1, 'Bathroom pipe installation', 'New supply and drain pipes for a full bathroom renovation.', 'approved', 4),
    ],
  }
}

function store() {
  const userId = currentUser().user_id
  if (!stores.has(userId)) stores.set(userId, userId === DEMO_WORKER_ID ? demoData() : { profile: null, posts: [] })
  return stores.get(userId)
}

const uploaded = (files) => files.map((file, index) => ({ id: Date.now() + index, image: URL.createObjectURL(file) }))

export async function listTrades() {
  await wait()
  return TRADES
}

export async function getMe() {
  await wait()
  return { full_name: currentUser().full_name ?? '' }
}

export async function getProfile() {
  await wait()
  const { profile } = store()
  if (!profile) throw new ApiError('Worker profile not found.', 404)
  return profile
}

export async function saveProfile(body) {
  await wait()
  const data = store()
  data.profile = {
    id: data.profile?.id ?? Date.now(),
    user_id: currentUser().user_id,
    bio: body.bio,
    base_latitude: body.base_latitude,
    base_longitude: body.base_longitude,
    search_radius_km: body.search_radius_km,
    trades: TRADES.filter((trade) => body.trade_ids.includes(trade.id)),
  }
  return data.profile
}

export async function listPosts() {
  await wait()
  return store().posts
}

export async function createPost({ title, description, photos }) {
  await wait()
  const data = store()
  if (!data.profile) throw new ApiError('Worker profile not found.', 404)
  const post = { id: Date.now(), title: title.trim(), description: description.trim(), moderation_status: 'pending', rejection_reason: '', photos: uploaded(photos) }
  data.posts = [post, ...data.posts]
  return post
}

export async function updatePost({ postId, title, description, photos }) {
  await wait()
  const post = store().posts.find((item) => item.id === postId)
  if (!post) throw new ApiError('Portfolio post not found.', 404)
  Object.assign(post, { title: title.trim(), description: description.trim(), moderation_status: 'pending', rejection_reason: '' })
  if (photos) post.photos = uploaded(photos)
  return post
}
