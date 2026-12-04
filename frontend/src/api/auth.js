import { apiRequest } from './client.js'

// Accounts module (backend tasks A1.1 and A1.2).

export function login({ identifier, password }) {
  return apiRequest('auth/login', { method: 'POST', auth: false, body: { identifier, password } })
}

export async function register({ fullName, identifier, password, role }) {
  const contact = identifier.includes('@') ? { email: identifier } : { phone: identifier }
  const body = { full_name: fullName, ...contact, password, role }
  const data = await apiRequest('auth/register', { method: 'POST', auth: false, body })
  // If register returns the new user instead of tokens, log in right away.
  return data?.access ? data : login({ identifier, password })
}

export function refreshAccessToken(refresh) {
  return apiRequest('auth/refresh', { method: 'POST', auth: false, body: { refresh } })
}

// The logged-in user. The JWT carries only the id and roles, not the name.
export function getMe() {
  return apiRequest('me')
}
