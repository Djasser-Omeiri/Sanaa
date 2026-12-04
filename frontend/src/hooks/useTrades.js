import { getTrades } from '../api/requests.js'

// The trade list rarely changes, so it is loaded once and shared by every screen.
let cached = null

export function loadTrades() {
  cached ??= getTrades().catch((error) => {
    cached = null // try again next time
    throw error
  })
  return cached
}

export function tradeName(trades, id) {
  return trades.find((trade) => trade.id === id)?.name ?? `#${id}`
}
