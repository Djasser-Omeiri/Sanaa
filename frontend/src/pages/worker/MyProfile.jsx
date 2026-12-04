import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Camera, CheckCircle2, Clock, ImageIcon, Images, MapPin, Pencil, Plus, Radar, UserRound, XCircle } from 'lucide-react'
import { getMe } from '../../api/auth.js'
import { getMyProfile, listMyPosts, photoUrl } from '../../api/workers.js'
import { Page } from '../../components/AppLayout.jsx'
import { EmptyState, ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { Avatar, Badge, Button, StatusBadge, Tabs } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { formatCoordinates, initialsOf } from '../../utils/format.js'

// What each moderation status means for the worker (FP3, FP4).
const STATUS_ICONS = { approved: CheckCircle2, pending: Clock, rejected: XCircle }
const FILTERS = ['all', 'approved', 'pending', 'rejected']

// GET workers/me/profile, GET me (the name) and, once a profile exists, GET workers/me/posts.
async function loadProfilePage() {
  const [profile, me] = await Promise.all([getMyProfile(), getMe()])
  const posts = profile ? await listMyPosts() : []
  return { profile, posts, name: me.full_name }
}

function PostCard({ post }) {
  const { t } = useTranslation()
  const status = post.moderation_status
  const Icon = STATUS_ICONS[status] ?? Clock
  const rejected = status === 'rejected'
  const cover = photoUrl(post.photos[0])
  return (
    <article className="card portfolio-card">
      <div className="portfolio-cover">
        {cover ? <img src={cover} alt={t('profile.coverAlt', { title: post.title })} /> : <ImageIcon size={34} aria-hidden="true" />}
        <span className="cover-badge"><StatusBadge status={status} /></span>
        <span className="photo-count"><Camera size={13} aria-hidden="true" />{t('profile.photoCount', { count: post.photos.length })}</span>
      </div>
      <div className="portfolio-body">
        <h3 dir="auto">{post.title}</h3>
        <p dir="auto">{post.description}</p>
        <small className={`status-line status-${status}`}><Icon size={14} aria-hidden="true" />{t(`profile.statusInfo.${status}`)}</small>
        {rejected && post.rejection_reason && <p className="alert"><b>{t('profile.reason')}</b> <span dir="auto">{post.rejection_reason}</span></p>}
        <Button variant={rejected ? 'primary' : 'outline'} to={`/worker/profile/posts/${post.id}/edit`}>
          <Pencil size={16} aria-hidden="true" />{rejected ? t('profile.editResubmit') : t('profile.editPost')}
        </Button>
      </div>
    </article>
  )
}

function ProfileView({ profile, posts, name, notice }) {
  const { t } = useTranslation()
  const [filter, setFilter] = useState('all')
  const counts = Object.fromEntries(FILTERS.map((key) => [key, posts.filter((post) => key === 'all' || post.moderation_status === key).length]))
  const shown = posts.filter((post) => filter === 'all' || post.moderation_status === filter)
  const displayName = name || t('profile.title')

  return (
    <>
      {notice && <p className="flash" role="status"><CheckCircle2 size={18} aria-hidden="true" />{t(notice)}</p>}

      <section className="card profile-hero" aria-label={t('profile.title')}>
        <div className="profile-cover" aria-hidden="true" />
        <div className="profile-hero-body">
          <Avatar initials={initialsOf(displayName)} size="xl" />
          <div className="profile-hero-info">
            <h2 dir="auto">{displayName}</h2>
            <div className="chip-row">{profile.trades.map((trade) => <Badge key={trade.id}>{trade.name}</Badge>)}</div>
          </div>
          <Button variant="outline" to="/worker/profile/edit"><Pencil size={16} aria-hidden="true" />{t('profile.editProfile')}</Button>
        </div>
        {profile.bio && <p className="profile-bio" dir="auto">{profile.bio}</p>}
        <dl className="profile-facts">
          <div>
            <dt><MapPin size={15} aria-hidden="true" />{t('profile.baseLocation')}</dt>
            <dd className="small" dir="ltr">{formatCoordinates(profile.base_latitude, profile.base_longitude)}</dd>
          </div>
          <div>
            <dt><Radar size={15} aria-hidden="true" />{t('profile.radius')}</dt>
            <dd>{t('common.km', { count: profile.search_radius_km })}</dd>
          </div>
          <div>
            <dt><CheckCircle2 size={15} aria-hidden="true" />{t('profile.approvedPosts')}</dt>
            <dd>{counts.approved}</dd>
          </div>
          <div>
            <dt><Clock size={15} aria-hidden="true" />{t('profile.waiting')}</dt>
            <dd>{counts.pending}</dd>
          </div>
        </dl>
      </section>

      <div className="section-heading">
        <div>
          <h2>{t('profile.portfolio')}</h2>
          <p className="muted">{t('profile.portfolioHint')}</p>
        </div>
        <Button className="show-mobile btn-block" to="/worker/profile/posts/new"><Plus size={18} aria-hidden="true" />{t('profile.addPost')}</Button>
      </div>

      <Tabs value={filter} onChange={setFilter} options={FILTERS.map((key) => [key, `${t(`filters.${key}`)} (${counts[key]})`])} />

      {shown.length > 0 ? (
        <div className="portfolio-grid">{shown.map((post) => <PostCard post={post} key={post.id} />)}</div>
      ) : (
        <EmptyState
          icon={Images}
          title={filter === 'all' ? t('profile.noPostsTitle') : t('common.nothingTitle')}
          text={filter === 'all' ? t('profile.noPostsText') : t('profile.nothingText')}
          action={filter === 'all' && <Button to="/worker/profile/posts/new"><Plus size={18} aria-hidden="true" />{t('profile.addFirst')}</Button>}
        />
      )}
    </>
  )
}

export default function MyProfile() {
  const { t } = useTranslation()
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
      title={t('profile.title')}
      subtitle={t('profile.subtitle')}
      actions={hasProfile && <Button className="hide-mobile" to="/worker/profile/posts/new"><Plus size={18} aria-hidden="true" />{t('profile.addPost')}</Button>}
    >
      {status === 'loading' && <LoadingState />}
      {status === 'error' && <ErrorState error={error} onRetry={retry} />}
      {status === 'ready' && !data.profile && (
        <EmptyState
          icon={UserRound}
          title={t('profile.createTitle')}
          text={t('profile.createText')}
          action={<Button to="/worker/profile/create"><Plus size={18} aria-hidden="true" />{t('profile.createButton')}</Button>}
        />
      )}
      {hasProfile && <ProfileView {...data} notice={notice} />}
    </Page>
  )
}
