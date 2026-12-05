import { useCallback } from 'react'
import { useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Images, MessageSquareText, Star, UserRound } from 'lucide-react'
import { listWorkerReviews } from '../../api/reviews.js'
import { getPublicProfile, photoUrl } from '../../api/workers.js'
import { Page } from '../../components/AppLayout.jsx'
import { EmptyState, ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { Avatar, Badge, Stars } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { formatDate, initialsOf } from '../../utils/format.js'

// The profile and the reviews come from two endpoints of two modules (B3.2 and B3.3), as the PDF asks.
async function loadPublicPage(profileId) {
  const [profile, reviews] = await Promise.all([getPublicProfile(profileId), listWorkerReviews(profileId)])
  return { profile, reviews }
}

function Score({ profile }) {
  const { t, i18n } = useTranslation()
  if (!profile.review_count) return <span className="muted">{t('publicProfile.noReviewsYet')}</span>
  const score = new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 }).format(profile.score)
  return (
    <span className="score">
      <Stars value={profile.score} />
      <b>{score}</b>
      <span className="muted">{t('publicProfile.reviewCount', { count: profile.review_count })}</span>
    </span>
  )
}

function PublicView({ profile, reviews }) {
  const { t, i18n } = useTranslation()
  const trades = profile.trades.map((trade) => trade.name)
  // full_name comes from the backend (B3.2); the trades stand in if it is ever empty.
  const name = profile.full_name?.trim()
  return (
    <>
      <section className="card profile-hero" aria-label={t('publicProfile.title')}>
        <div className="profile-cover" aria-hidden="true" />
        <div className="profile-hero-body">
          {name ? <Avatar initials={initialsOf(name)} size="xl" /> : <span className="avatar avatar-xl"><UserRound size={44} aria-hidden="true" /></span>}
          <div className="profile-hero-info">
            <h2 dir="auto">{name || trades.join(' · ')}</h2>
            {name
              ? <div className="chip-row">{trades.map((trade) => <Badge key={trade}>{trade}</Badge>)}</div>
              : <p className="muted">{t('publicProfile.tradesLabel', { count: trades.length })}</p>}
          </div>
          <Score profile={profile} />
        </div>
        {profile.bio && <p className="profile-bio" dir="auto">{profile.bio}</p>}
        <div className="profile-spacer" />
      </section>

      <div className="section-heading"><h2>{t('publicProfile.portfolio')}</h2></div>
      {profile.portfolio.length === 0 ? (
        <EmptyState icon={Images} title={t('publicProfile.noPostsTitle')} />
      ) : (
        <div className="portfolio-grid">
          {profile.portfolio.map((post) => (
            <article className="card portfolio-card" key={post.id}>
              <div className="portfolio-cover">
                {photoUrl(post.photos[0]) && <img src={photoUrl(post.photos[0])} alt={t('profile.coverAlt', { title: post.title })} />}
              </div>
              <div className="portfolio-body">
                <h3 dir="auto">{post.title}</h3>
                <p dir="auto">{post.description}</p>
                {post.photos.length > 1 && (
                  <ul className="thumb-row">
                    {post.photos.slice(1).map((photo, index) => (
                      <li key={photo.id}><a href={photoUrl(photo)} target="_blank" rel="noreferrer"><img src={photoUrl(photo)} alt={t('postForm.photoNumber', { number: index + 2 })} /></a></li>
                    ))}
                  </ul>
                )}
              </div>
            </article>
          ))}
        </div>
      )}

      <div className="section-heading"><h2>{t('publicProfile.reviews')}</h2></div>
      {reviews.length === 0 ? (
        <EmptyState icon={MessageSquareText} title={t('publicProfile.noReviewsYet')} text={t('publicProfile.noReviewsText')} />
      ) : (
        <div className="grid-2">
          {reviews.map((review) => (
            <article className="card review" key={review.id}>
              <span className="avatar avatar-md"><Star size={20} aria-hidden="true" /></span>
              <div>
                <Stars value={review.rating} />
                <small>{formatDate(review.created_at, i18n.language)}</small>
                {review.comment ? <p dir="auto">{review.comment}</p> : <p className="muted">{t('publicProfile.noComment')}</p>}
              </div>
            </article>
          ))}
        </div>
      )}
    </>
  )
}

// Clients open a worker from the search (E2.1): /client/workers/:id, where :id is the profile id.
export function ClientWorkerPage() {
  const { t } = useTranslation()
  const { id } = useParams()
  const loader = useCallback(() => loadPublicPage(id), [id])
  const { status, data, error, retry } = useLoad(loader)
  return (
    <Page title={t('publicProfile.title')} subtitle={t('publicProfile.subtitle')} back={{ to: '/client/workers', label: t('publicProfile.backToSearch') }}>
      {status === 'loading' && <LoadingState />}
      {status === 'error' && <ErrorState error={error} onRetry={retry} />}
      {status === 'ready' && <PublicView {...data} />}
    </Page>
  )
}
