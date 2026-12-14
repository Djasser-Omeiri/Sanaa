
import { clearTokens, getTokens, setTokens } from '../auth/tokenStorage.js'
import { refreshAccessToken } from './auth.js'

// The API through Traefik, the only address the React app knows (M4.4): http://localhost/api/v1
// with npm run dev (see frontend/.env.example). The image behind Traefik (M5.2) is built with
// "/api/v1": the API of the host that served the app, so the same image works on any address.
export const API_BASE_URL = new URL(
  import.meta.env.VITE_API_URL ?? 'http://localhost/api/v1',
  window.location.origin,
).href.replace(/\/+$/, '')

// Uploaded images come back as paths like "/media/portfolio/abc.jpg", served by the backend host.
export function mediaUrl(path) {
  if (!path) return null
  if (/^(https?:|blob:)/.test(path)) return path
  return new URL(`/${path.replace(/^\/+/, '')}`, API_BASE_URL).href
}

export class ApiError extends Error {
  constructor(message, status, fields = {}) {
    super(message)
    this.status = status
    this.fields = fields
  }
}

// The backend answers business errors with {"message": ...} and DRF validation errors with {field: [...]}.
function toApiError(status, data) {
  // Traefik's login rate limit (M5.5) answers 429 with a plain-text body.
  if (status === 429) {
    return new ApiError('Too many attempts. Please wait a minute and try again.', status)
  }
  if (data?.message) return new ApiError(data.message, status)
  if (data?.detail) return new ApiError(data.detail, status)

  // DRF nests errors for list fields, e.g. {"photos": {"0": ["Accepted photo formats: ..."]}}.
  const flatten = (value) =>
    Array.isArray(value)
      ? value.flatMap(flatten)
      : value && typeof value === 'object'
        ? Object.values(value).flatMap(flatten)
        : [String(value)]

  const fields = Object.fromEntries(
    Object.entries(data ?? {}).map(([field, value]) => [
      field,
      flatten(value).join(' '),
    ])
  )

  return new ApiError(
    fields.non_field_errors ?? `Something went wrong (error ${status}). Please try again.`,
    status,
    fields
  )
}

// Uploaded files (FormData) go as multipart; the browser sets that Content-Type itself.
async function send(path, { body, auth, headers, ...options }) {
  const { access } = getTokens()

  // FormData (file uploads) is sent as it is: the browser sets the multipart Content-Type itself.
  const isForm = body instanceof FormData
  let response
  try {
    response = await fetch(`${API_BASE_URL}/${path}`, {
      ...options,
      headers: {
        ...(isForm ? {} : { 'Content-Type': 'application/json' }),
        ...(auth && access ? { Authorization: `Bearer ${access}` } : {}),
        ...headers,
      },
      body: body === undefined || isForm ? body : JSON.stringify(body),
    })
  } catch {
    throw new ApiError('Cannot reach the server. Check your connection.', 0)
  }
  const data = response.status === 204 ? null : await response.json().catch(() => null)
  return { response, data }
}

export async function apiRequest(path, { auth = true, ...options } = {}) {
  let { response, data } = await send(path, { auth, ...options })
  const { refresh } = getTokens()
  if (response.status === 401 && auth && refresh) {
    try {
      setTokens(await refreshAccessToken(refresh))
    } catch {
      clearTokens()
      throw new ApiError('Your session has expired. Please log in again.', 401)
    }
    ;({ response, data } = await send(path, { auth, ...options }))
  }
  if (!response.ok) throw toApiError(response.status, data)
  return data
}

const PAGE_SIZE = 100 // the backend's maximum limit (common/pagination.py)

// Reads every page of a limit/offset list and returns all the results.
export async function listAll(path) {
  const results = []
  const separator = path.includes('?') ? '&' : '?'
  for (let offset = 0; ; offset += PAGE_SIZE) {
    const page = await apiRequest(`${path}${separator}limit=${PAGE_SIZE}&offset=${offset}`)
    results.push(...page.results)
    if (!page.next) return results
  }
}
