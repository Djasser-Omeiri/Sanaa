// Where each role lands after login. A user with several roles goes to the first match.
export const ROLE_HOME = { staff: '/staff', worker: '/worker', client: '/client' }

export function homeFor(user) {
  const role = Object.keys(ROLE_HOME).find((name) => user?.roles.includes(name))
  return role ? ROLE_HOME[role] : '/'
}

// Sends the user back to the page that asked them to log in, but only inside their own home area.
// An account with several roles (the demo staff account is also a worker) always lands on its main
// area: a /worker link left from an earlier session must not send a staff member to the worker pages.
export function landingPath(user, from) {
  const home = homeFor(user)
  const allowed = from && home !== '/' && (from === home || from.startsWith(`${home}/`))
  return allowed ? from : home
}
