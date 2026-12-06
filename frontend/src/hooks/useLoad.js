import { useEffect, useState } from 'react'

// Runs an async loader when the screen opens. `loader` must be stable (module function or useCallback).
export function useLoad(loader) {
  const [result, setResult] = useState({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let active = true
    loader().then(
      (data) => active && setResult({ status: 'ready', data }),
      (error) => active && setResult({ status: 'error', error }),
    )
    return () => { active = false }
  }, [loader, attempt])

  const retry = () => {
    setResult({ status: 'loading' })
    setAttempt((count) => count + 1)
  }
  // Loads again but keeps the current data on screen until the new data arrives (after an action).
  const reload = () => setAttempt((count) => count + 1)
  return { ...result, retry, reload }
}
