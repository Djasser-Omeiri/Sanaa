import { lazy, Suspense, useCallback, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Clock, MapPin, Radar, Search, ShieldCheck, UserRound, Wrench } from 'lucide-react'
import { listNearbyRequests } from '../../api/requests.js'
import { getMyProfile } from '../../api/workers.js'
import { Page } from '../../components/AppLayout.jsx'
import { EmptyState, ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { Badge, Button, StatusBadge } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { loadTrades, tradeName } from '../../hooks/useTrades.js'
import { formatDate } from '../../utils/format.js'

const AreaMap = lazy(() => import('../../components/AreaMap.jsx'))
const RADIUS_MIN = 1
const RADIUS_SCALE_MAX = 100

// The worker's profile gives the base location, trades and default radius (B1.1).
const loadSetup = async () => {
  const [profile, trades] = await Promise.all([getMyProfile(), loadTrades()])
  return { profile, trades }
}

export function NearbyCard({ request, trades }) {
  const { t, i18n } = useTranslation()
  return (
    <article className="card nearby-card">
      <div className="nearby-head">
        <h3><Wrench size={17} aria-hidden="true" />{tradeName(trades, request.trade_id)}</h3>
        <StatusBadge status={request.status} />
      </div>
      <p className="clamp-3" dir="auto">{request.description}</p>
      <small className="meta-line">
        <span><MapPin size={14} aria-hidden="true" /><span dir="auto">{request.general_area}</span></span>
        <span><Clock size={14} aria-hidden="true" />{formatDate(request.created_at, i18n.language)}</span>
      </small>
      <Button className="btn-block" to={`/worker/nearby/${request.id}`}>{t('nearby.view')}</Button>
    </article>
  )
}

function NearbyList({ profile, trades }) {
  const { t } = useTranslation()
  const [radius, setRadius] = useState(profile.search_radius_km) // slider value
  const [searchedRadius, setSearchedRadius] = useState(profile.search_radius_km) // radius of the list shown
  // The profile radius is the default; another value is sent as radius_km for this search only (C2.2).
  const loader = useCallback(
    () => listNearbyRequests(searchedRadius === profile.search_radius_km ? undefined : searchedRadius),
    [searchedRadius, profile.search_radius_km],
  )
  const { status, data, error, retry } = useLoad(loader)
  const center = useMemo(() => [Number(profile.base_latitude), Number(profile.base_longitude)], [profile.base_latitude, profile.base_longitude])
  const sliderMax = Math.max(RADIUS_SCALE_MAX, profile.search_radius_km)

  return (
    <>
      <form className="card filters-bar" onSubmit={(event) => { event.preventDefault(); setSearchedRadius(radius) }}>
        <div className="radius-control grow">
          <label htmlFor="nearby-radius"><Radar size={16} aria-hidden="true" />{t('nearby.radius')} <b>{t('common.km', { count: radius })}</b></label>
          <input id="nearby-radius" type="range" min={RADIUS_MIN} max={sliderMax} value={radius} onChange={(event) => setRadius(Number(event.target.value))} />
        </div>
        <div className="chip-row">{profile.trades.map((trade) => <Badge key={trade.id} tone="navy">{trade.name}</Badge>)}</div>
        <Button type="submit" disabled={radius === searchedRadius && status !== 'error'}><Search size={16} aria-hidden="true" />{t('nearby.search')}</Button>
      </form>

      <div className="split nearby-split">
        <div className="stack">
          {status === 'loading' && <LoadingState />}
          {status === 'error' && <ErrorState error={error} onRetry={retry} />}
          {status === 'ready' && (
            <>
              <p className="muted" role="status">{t('nearby.count', { count: data.length, km: searchedRadius })}</p>
              {data.length === 0 ? (
                <EmptyState icon={Search} title={t('nearby.emptyTitle')} text={t('nearby.emptyText')} />
              ) : (
                data.map((request) => <NearbyCard key={request.id} request={request} trades={trades} />)
              )}
            </>
          )}
        </div>
        <aside className="card stack map-card">
          <h3>{t('nearby.mapTitle')}</h3>
          <Suspense fallback={<div className="location-map map">{t('common.loading')}</div>}>
            <AreaMap center={center} radiusKm={searchedRadius} label={t('nearby.mapLabel', { count: searchedRadius })} />
          </Suspense>
          <p className="note"><ShieldCheck size={18} aria-hidden="true" />{t('nearby.privacy')}</p>
        </aside>
      </div>
    </>
  )
}

export default function NearbyRequests() {
  const { t } = useTranslation()
  const { status, data, error, retry } = useLoad(loadSetup)
  return (
    <Page title={t('nearby.title')} subtitle={t('nearby.subtitle')}>
      {status === 'loading' && <LoadingState />}
      {status === 'error' && <ErrorState error={error} onRetry={retry} />}
      {status === 'ready' && !data.profile && (
        <EmptyState
          icon={UserRound}
          title={t('profile.createTitle')}
          text={t('nearby.noProfile')}
          action={<Button to="/worker/profile/create">{t('profile.createButton')}</Button>}
        />
      )}
      {status === 'ready' && data.profile && <NearbyList profile={data.profile} trades={data.trades} />}
    </Page>
  )
}
