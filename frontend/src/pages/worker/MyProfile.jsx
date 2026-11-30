import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Camera, CheckCircle2, Clock, ImageIcon, Images, MapPin, Pencil, Plus, Radar, UserRound, XCircle } from 'lucide-react'
import { getMe, getMyProfile, listMyPosts, photoUrl } from '../../api/workers.js'
import { Page } from '../../components/AppLayout.jsx'
import { Avatar, Badge, Button, StatusBadge, Tabs } from '../../components/ui.jsx'
import { formatCoordinates, initialsOf } from './format.js'
import { EmptyState, ErrorState, LoadingState } from './StatusViews.jsx'
import { useLoad } from './useLoad.js'

// What each moderation status means for the worker (FP3, FP4).
const STATUS_INFO = {
  approved: [CheckCircle2, 'Visible to clients'],
  pending: [Clock, 'Waiting for staff review'],
  rejected: [XCircle, 'Hidden from clients until you edit and resubmit'],
}

const FILTERS = [['all', 'All'], ['approved', 'Approved'], ['pending', 'Pending'], ['rejected', 'Rejected']]

// GET workers/me/profile, GET me (the name) and, once a profile exists, GET workers/me/posts.
async function loadProfilePage() {
  const [profile, me] = await Promise.all([getMyProfile(), getMe()])
  const posts = profile ? await listMyPosts() : []
  return { profile, posts, name: me.full_name }
}

function PostCard({ post }) {
  const status = post.moderation_status
  const [Icon, text] = STATUS_INFO[status] ?? STATUS_INFO.pending
  const rejected = status === 'rejected'
  const cover = photoUrl(post.photos[0])
  return (
    <article className="card portfolio-card">
      <div className="portfolio-cover">
        {cover ? <img src={cover} alt={`${post.title}, cover photo`} /> : <ImageIcon size={34} aria-hidden="true" />}
        <span className="cover-badge"><StatusBadge status={status} /></span>
        <span className="photo-count"><Camera size={13} aria-hidden="true" />{post.photos.length} photos</span>
      </div>
      <div className="portfolio-body">
        <h3>{post.title}</h3>
        <p>{post.description}</p>
        <small className={`status-line status-${status}`}><Icon size={14} aria-hidden="true" />{text}</small>
        {rejected && post.rejection_reason && <p className="alert"><b>Reason:</b> {post.rejection_reason}</p>}
        <Button variant={rejected ? 'primary' : 'outline'} to={`/worker/profile/posts/${post.id}/edit`}>
          <Pencil size={16} aria-hidden="true" />{rejected ? 'Edit & resubmit' : 'Edit post'}
        </Button>
      </div>
    </article>
  )
}

function ProfileView({ profile, posts, name, notice }) {
  const [filter, setFilter] = useState('all')
  const counts = Object.fromEntries(FILTERS.map(([key]) => [key, posts.filter((post) => key === 'all' || post.moderation_status === key).length]))
  const shown = posts.filter((post) => filter === 'all' || post.moderation_status === filter)
  const displayName = name || 'Your profile'

  return (
    <>
      {notice && <p className="flash" role="status"><CheckCircle2 size={18} aria-hidden="true" />{notice}</p>}

      <section className="card profile-hero" aria-label="Your profile">
        <div className="profile-cover" aria-hidden="true" />
        <div className="profile-hero-body">
          <Avatar initials={initialsOf(displayName)} size="xl" />
          <div className="profile-hero-info">
            <h2>{displayName}</h2>
            <div className="chip-row">{profile.trades.map((trade) => <Badge key={trade.id}>{trade.name}</Badge>)}</div>
          </div>
          <Button variant="outline" to="/worker/profile/edit"><Pencil size={16} aria-hidden="true" />Edit profile</Button>
        </div>
        {profile.bio && <p className="profile-bio">{profile.bio}</p>}
        <dl className="profile-facts">
          <div>
            <dt><MapPin size={15} aria-hidden="true" />Base location</dt>
            <dd className="small">{formatCoordinates(profile.base_latitude, profile.base_longitude)}</dd>
          </div>
          <div>
            <dt><Radar size={15} aria-hidden="true" />Search radius</dt>
            <dd>{profile.search_radius_km} km</dd>
          </div>
          <div>
            <dt><CheckCircle2 size={15} aria-hidden="true" />Approved posts</dt>
            <dd>{counts.approved}</dd>
          </div>
          <div>
            <dt><Clock size={15} aria-hidden="true" />Waiting for review</dt>
            <dd>{counts.pending}</dd>
          </div>
        </dl>
      </section>

      <div className="section-heading">
        <div>
          <h2>My portfolio</h2>
          <p className="muted">Clients only see approved posts. New and edited posts wait for staff review.</p>
        </div>
        <Button className="show-mobile btn-block" to="/worker/profile/posts/new"><Plus size={18} aria-hidden="true" />Add post</Button>
      </div>

      <Tabs value={filter} onChange={setFilter} options={FILTERS.map(([key, label]) => [key, `${label} (${counts[key]})`])} />

      {shown.length > 0 ? (
        <div className="portfolio-grid">{shown.map((post) => <PostCard post={post} key={post.id} />)}</div>
      ) : (
        <EmptyState
          icon={Images}
          title={filter === 'all' ? 'No posts yet' : 'Nothing here'}
          text={filter === 'all' ? 'Show clients your best work. Each post needs at least 3 photos.' : 'You have no posts with this status.'}
          action={filter === 'all' && <Button to="/worker/profile/posts/new"><Plus size={18} aria-hidden="true" />Add your first post</Button>}
        />
      )}
    </>
  )
}

export default function MyProfile() {
  const location = useLocation()
  const navigate = useNavigate()
  const { status, data, error, retry } = useLoad(loadProfilePage)
  // Show the "saved" notice once: keep it here, then drop it from the history entry so a reload hides it.
  const [notice] = useState(location.state?.notice)
  useEffect(() => {
    if (location.state?.notice) navigate(location.pathname, { replace: true, state: null })
  }, [location.pathname, location.state, navigate])
  const hasProfile = status === 'ready' && data.profile

  return (
    <Page
      title="My profile & portfolio"
      subtitle="Manage what clients see about you."
      actions={hasProfile && <Button className="hide-mobile" to="/worker/profile/posts/new"><Plus size={18} aria-hidden="true" />Add post</Button>}
    >
      {status === 'loading' && <LoadingState label="Loading your profile…" />}
      {status === 'error' && <ErrorState error={error} onRetry={retry} />}
      {status === 'ready' && !data.profile && (
        <EmptyState
          icon={UserRound}
          title="Create your worker profile"
          text="Add your trades, your base location and how far you travel. You need a profile to see nearby requests and publish your work."
          action={<Button to="/worker/profile/create"><Plus size={18} aria-hidden="true" />Create profile</Button>}
        />
      )}
      {hasProfile && <ProfileView {...data} notice={notice} />}
    </Page>
  )
}
