import { ClipboardList, MapPin, Send, Star } from 'lucide-react'
import { Page } from '../components/AppLayout.jsx'
import { Button, StatusBadge } from '../components/ui.jsx'
import { applications, nearbyRequests } from '../data/mock.js'

export function WorkerDashboard() {
  const stats = [[ClipboardList, nearbyRequests.length, 'Nearby requests'], [Send, applications.length, 'Applications'], [Star, '4.7', 'Your score']]
  return (
    <Page title="Dashboard" subtitle="Your activity at a glance.">
      <section className="banner solid"><div><h2>Welcome back, Ahmed</h2><p>New requests matching your trade are waiting.</p></div></section>
      <div className="grid-3">{stats.map(([Icon, value, label]) => <article className="card stat" key={label}><Icon size={28} /><strong>{value}</strong><span>{label}</span></article>)}</div>
      <div className="section-heading"><h2>Latest nearby requests</h2><Button variant="soft" to="/worker/nearby">View all</Button></div>
      <div className="stack">{nearbyRequests.slice(0, 2).map((request) => <NearbyCard request={request} key={request.id} />)}</div>
    </Page>
  )
}

function NearbyCard({ request }) {
  return (
    <article className="card nearby-card">
      <h3>{request.title} <StatusBadge status={request.status} /></h3>
      <p>{request.description}</p>
      <small><MapPin size={14} />{request.area} · {request.distance} · {request.date}</small>
      <Button className="btn-block" to={`/worker/nearby/${request.id}`}>View request</Button>
    </article>
  )
}
