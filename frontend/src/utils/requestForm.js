// Rules of the "Post a job request" form (task E1.2). They mirror the backend (task C1.2), so
// most mistakes are shown before anything is sent. The backend still checks everything again.

export const MAX_PHOTOS = 3
export const MAX_PHOTO_MB = 5
export const ALLOWED_PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp']
export const MAX_DESCRIPTION = 2000
export const MAX_GENERAL_AREA = 120

// Check new photos before adding them. Returns the files to keep and an error key (or null).
export function checkPhotos(current, added) {
  const accepted = []
  let error = null
  for (const file of added) {
    if (!ALLOWED_PHOTO_TYPES.includes(file.type)) {
      error = { key: 'postRequest.errors.photoFormat', name: file.name }
    } else if (file.size > MAX_PHOTO_MB * 1024 * 1024) {
      error = { key: 'postRequest.errors.photoSize', name: file.name }
    } else if (current.length + accepted.length >= MAX_PHOTOS) {
      error = { key: 'postRequest.errors.tooManyPhotos' }
    } else {
      accepted.push(file)
    }
  }
  return { accepted, error }
}

// Returns {field: translationKey} for every problem; an empty object means the form is valid.
export function validateRequestForm({ tradeId, description, generalArea, position }) {
  const errors = {}
  if (!tradeId) errors.tradeId = 'postRequest.errors.trade'
  if (!description.trim()) errors.description = 'postRequest.errors.description'
  else if (description.length > MAX_DESCRIPTION) errors.description = 'postRequest.errors.descriptionLong'
  if (!generalArea.trim()) errors.generalArea = 'postRequest.errors.generalArea'
  else if (generalArea.length > MAX_GENERAL_AREA) errors.generalArea = 'postRequest.errors.generalAreaLong'
  if (!position) errors.location = 'postRequest.errors.location'
  return errors
}

// The backend accepts at most 6 decimals for latitude and longitude.
export const toCoordinate = (value) => Number(value).toFixed(6)

// multipart/form-data body for POST /requests and PATCH /requests/{id}. Photos are sent as repeated
// "photos" fields. When editing, keepPhotoIds lists the existing photos to keep (the others are removed).
export function buildRequestFormData({ tradeId, description, generalArea, position, photos }, keepPhotoIds = null) {
  const data = new FormData()
  data.append('trade_id', String(tradeId))
  data.append('description', description.trim())
  data.append('latitude', toCoordinate(position.lat))
  data.append('longitude', toCoordinate(position.lng))
  data.append('general_area', generalArea.trim())
  for (const photo of photos) data.append('photos', photo)
  if (keepPhotoIds) for (const id of keepPhotoIds) data.append('keep_photo_ids', String(id))
  return data
}

// Backend field names -> form fields, to show server errors next to the right input.
const SERVER_FIELDS = {
  trade_id: 'tradeId',
  description: 'description',
  general_area: 'generalArea',
  latitude: 'location',
  longitude: 'location',
  photos: 'photos',
}

export function mapServerErrors(fields = {}) {
  const errors = {}
  for (const [name, message] of Object.entries(fields)) {
    const field = SERVER_FIELDS[name]
    if (field) errors[field] = message
  }
  return errors
}
