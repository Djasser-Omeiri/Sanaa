import { apiRequest, listAll } from './client.js'

// Jobs module: job requests (backend tasks C1.2, C2.2 and C2.5), plus trades (B1.2).

export function getTrades() {
  return apiRequest('trades') // [{id, name}]
}

// formData comes from buildRequestFormData (utils/requestForm.js).
export function createRequest(formData) {
  return apiRequest('requests', { method: 'POST', body: formData })
}

// ---- client side (E2.2) ----

// The client's own requests, newest first, with the exact location and photos (C1.2).
export function listMyRequests() {
  return listAll('requests/mine')
}

// Applicants of the client's own request: phone, trades, approved portfolio and score (C2.3).
// Only the client who created the request may call it (403 for anyone else).
export function listApplicants(requestId) {
  return listAll(`requests/${requestId}/applications`)
}

// ---- worker side (D2.2) ----

// Open requests of the worker's trades inside the radius, closest first, general area only (C2.2).
// Without radiusKm the radius saved on the worker profile is used.
export function listNearbyRequests(radiusKm) {
  return listAll(radiusKm ? `requests/nearby?radius_km=${radiusKm}` : 'requests/nearby')
}

// Apply to an open request of one of the worker's trades; once per request (C2.1).
export function applyToRequest(requestId) {
  return apiRequest(`requests/${requestId}/apply`, { method: 'POST' })
}

// The worker's applications with their status and a short view of each request (C2.4).
export function listMyApplications() {
  return listAll('applications/mine')
}

// The owner gets { view: "owner", ...everything }; a worker gets { view: "worker", general area only } (C2.5).
export function getRequest(requestId) {
  return apiRequest(`requests/${requestId}`)
}

// ---- confirm and complete (E3.1) ----

// The owner chooses one applicant: the request becomes worker_confirmed, the others not_selected (C3.1).
export function confirmWorker(requestId, applicationId) {
  return apiRequest(`requests/${requestId}/confirm/${applicationId}`, { method: 'POST' })
}

// The owner marks the job as done once a worker is confirmed; then they can review the worker (C3.3).
export function completeRequest(requestId) {
  return apiRequest(`requests/${requestId}/complete`, { method: 'POST' })
}

// ---- request moderation (staff approve client requests before workers see them) ----

// The owner edits a request that is waiting for approval or was rejected; it goes back to "pending".
// Same fields as createRequest, plus keep_photo_ids: the existing photos to keep (the others are removed).
export function updateRequest(requestId, formData) {
  return apiRequest(`requests/${requestId}`, { method: 'PATCH', body: formData })
}

// Staff: requests by moderation status, "pending" (oldest first), "approved" or "rejected" (latest
// decision first). Never with the exact location or a phone number (FC2).
export function listStaffRequests(status = 'pending') {
  return apiRequest(`staff/requests?status=${status}`)
}

// Only pending requests can be decided (409 otherwise).
export function approveRequest(requestId) {
  return apiRequest(`staff/requests/${requestId}/approve`, { method: 'POST' })
}

// The reason is required; the client sees it and can edit and resend the request.
export function rejectRequest(requestId, reason) {
  return apiRequest(`staff/requests/${requestId}/reject`, { method: 'POST', body: { rejection_reason: reason.trim() } })
}
