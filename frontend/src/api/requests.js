import { apiRequest, listAll } from './client.js'

// Jobs module: job requests (backend tasks C1.2, C2.2 and C2.5), plus trades (B1.2).

export function getTrades() {
  return apiRequest('trades') // [{id, name}]
}

// formData comes from buildRequestFormData (utils/requestForm.js).
export function createRequest(formData) {
  return apiRequest('requests', { method: 'POST', body: formData })
}

// Open requests of the worker's trades inside the radius, closest first, general area only (C2.2).
// Without radiusKm the radius saved on the worker profile is used.
export function listNearbyRequests(radiusKm) {
  return listAll(radiusKm ? `requests/nearby?radius_km=${radiusKm}` : 'requests/nearby')
}

// The owner gets { view: "owner", ...everything }; a worker gets { view: "worker", general area only } (C2.5).
export function getRequest(requestId) {
  return apiRequest(`requests/${requestId}`)
}
