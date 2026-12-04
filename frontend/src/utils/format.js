export function initialsOf(name = '') {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0].toUpperCase()).join('') || '?'
}

export function formatCoordinates(latitude, longitude) {
  const lat = Number(latitude)
  const lng = Number(longitude)
  return `${Math.abs(lat).toFixed(4)}° ${lat >= 0 ? 'N' : 'S'}, ${Math.abs(lng).toFixed(4)}° ${lng >= 0 ? 'E' : 'W'}`
}

// Dates in the user's language (ar, fr or en).
export function formatDate(value, language) {
  if (!value) return ''
  return new Intl.DateTimeFormat(language, { day: 'numeric', month: 'short', year: 'numeric' }).format(new Date(value))
}

// Distances in km with at most one decimal, in the user's language (ar, fr or en).
export function formatDistance(km, language) {
  return new Intl.NumberFormat(language, { maximumFractionDigits: 1 }).format(km)
}
