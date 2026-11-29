import { apiRequest } from './client.js'

// Job requests and trades (backend tasks C1.2 and B1.2).

export function getTrades() {
  return apiRequest('trades') // [{id, name}]
}

// formData comes from buildRequestFormData (utils/requestForm.js).
export function createRequest(formData) {
  return apiRequest('requests', { method: 'POST', body: formData })
}
