import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

// A one-time success message passed with navigate(path, { state: { notice: 'i18n.key' } }).
// The state is cleared right away so the message does not come back after a reload.
export function useNotice() {
  const location = useLocation()
  const navigate = useNavigate()
  const [notice] = useState(location.state?.notice)
  useEffect(() => {
    if (location.state?.notice) navigate(location.pathname, { replace: true, state: null })
  }, [location.pathname, location.state, navigate])
  return notice
}
