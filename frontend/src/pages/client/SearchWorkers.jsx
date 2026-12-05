import { lazy, Suspense, useCallback, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { LocateFixed, MapPin, Navigation, Search, ShieldCheck, UserRound, Wrench } from 'lucide-react'
import { searchWorkers } from '../../api/workers.js'
import { Page } from '../../components/AppLayout.jsx'
import { EmptyState, ErrorState, LoadingState } from '../../components/StatusViews.jsx'
import { Avatar, Badge, Button, Field } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { loadTrades } from '../../hooks/useTrades.js'
import { formatDistance, initialsOf } from '../../utils/format.js'

const LocationMap = lazy(() => import('../../components/LocationMap.jsx'))
const RADIUS_OPTIONS = [5, 10, 20, 50, 100]
const DEFAULT_RADIUS = 20

// The search lives in the URL (?trade=&lat=&lng=&radius=), so "back" from a worker page keeps the results.
function readSearch(params) {
  const trade = Number(params.get('trade'))
  const lat = Number(params.get('lat'))
  const lng = Number(params.get('lng'))
  const radius = Number(params.get('radius')) || DEFAULT_RADIUS
  const complete = trade > 0 && params.get('lat') !== null && params.get('lng') !== null && Number.isFinite(lat) && Number.isFinite(lng)
  return complete ? { tradeId: trade, latitude: lat, longitude: lng, radiusKm: radius } : null
}

function WorkerResult({ worker }) {
  const { t, i18n } = useTranslation()
  const trades = worker.trades.map((trade) => trade.name).join(' · ')
  // full_name comes from the backend (B2.3); the trades stand in if it is ever empty.
  const name = worker.full_name?.trim()
  return (
    <article className="card worker-result">
      {name ? <Avatar initials={initialsOf(name)} size="lg" /> : <span className="avatar avatar-lg"><UserRound size={30} aria-hidden="true" /></span>}
      <div className="worker-result-body">
        <h3 dir="auto">{name || trades}</h3>
        <div className="chip-row">
          {name && <span className="worker-trades"><Wrench size={14} aria-hidden="true" />{trades}</span>}
          <Badge tone="navy"><Navigation size={12} aria-hidden="true" /> {worker.distance_km < 0.1 ? t('search.veryClose') : t('search.distance', { km: formatDistance(worker.distance_km, i18n.language) })}</Badge>
        </div>
        {worker.bio ? <p className="clamp-3" dir="auto">{worker.bio}</p> : <p className="muted">{t('search.noBio')}</p>}
      </div>
      <Button variant="outline" to={`/client/workers/${worker.id}`}>{t('search.viewProfile')}</Button>
    </article>
  )
}

function Results({ search }) {
  const { t } = useTranslation()
  const loader = useCallback(() => searchWorkers(search), [search])
  const { status, data, error, retry } = useLoad(loader)
  if (status === 'loading') return <LoadingState />
  if (status === 'error') return <ErrorState error={error} onRetry={retry} />
  if (data.length === 0) return <EmptyState icon={Search} title={t('search.emptyTitle')} text={t('search.emptyText')} />
  return (
    <div className="stack">
      <p className="muted" role="status">{t('search.count', { count: data.length, km: search.radiusKm })}</p>
      {data.map((worker) => <WorkerResult key={worker.id} worker={worker} />)}
    </div>
  )
}

function SearchForm({ trades, initial, onSearch }) {
  const { t } = useTranslation()
  const [tradeId, setTradeId] = useState(initial ? String(initial.tradeId) : '')
  const [radiusKm, setRadiusKm] = useState(initial?.radiusKm ?? DEFAULT_RADIUS)
  const [position, setPosition] = useState(initial ? { lat: initial.latitude, lng: initial.longitude } : null)
  const [focus, setFocus] = useState(null)
  const [geo, setGeo] = useState(initial ? 'manual' : 'ask') // ask | locating | located | denied | unavailable | manual
  const [errors, setErrors] = useState({})

  const choose = (latlng) => {
    setPosition({ lat: latlng.lat, lng: latlng.lng })
    setErrors((current) => ({ ...current, location: undefined }))
  }

  // The location is asked only after the client agrees (FC2); it is sent only for this search.
  const detect = () => {
    if (!navigator.geolocation) return setGeo('unavailable')
    setGeo('locating')
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        const found = { lat: coords.latitude, lng: coords.longitude }
        choose(found)
        setFocus(found)
        setGeo('located')
      },
      (error) => setGeo(error.code === error.PERMISSION_DENIED ? 'denied' : 'unavailable'),
      { timeout: 10000 },
    )
  }

  function submit(event) {
    event.preventDefault()
    const found = {}
    if (!tradeId) found.trade = t('search.errors.trade')
    if (!position) found.location = t('search.errors.location')
    setErrors(found)
    if (Object.keys(found).length) return
    onSearch({ tradeId: Number(tradeId), latitude: position.lat, longitude: position.lng, radiusKm })
  }

  return (
    <form className="card search-form" onSubmit={submit} noValidate>
      <div className="stack">
        <Field label={t('search.trade')}>
          <select value={tradeId} onChange={(event) => { setTradeId(event.target.value); setErrors((c) => ({ ...c, trade: undefined })) }} aria-invalid={Boolean(errors.trade)}>
            <option value="" disabled>{t('postRequest.selectTrade')}</option>
            {trades.map((trade) => <option key={trade.id} value={trade.id}>{trade.name}</option>)}
          </select>
        </Field>
        {errors.trade && <p className="form-error" role="alert">{errors.trade}</p>}
        <div className="field">
          <span>{t('search.radius')}</span>
          <div className="tabs radius-tabs" role="radiogroup" aria-label={t('search.radius')}>
            {RADIUS_OPTIONS.map((km) => (
              <button key={km} type="button" role="radio" aria-checked={radiusKm === km} className={radiusKm === km ? 'active' : ''} onClick={() => setRadiusKm(km)}>
                {t('common.km', { count: km })}
              </button>
            ))}
          </div>
        </div>
        <Button type="submit" className="btn-block"><Search size={18} aria-hidden="true" />{t('search.submit')}</Button>
      </div>
      <div className="stack">
        <div className="field">
          <span>{t('search.location')}</span>
          {geo === 'ask' && (
            <div className="consent">
              <ShieldCheck size={22} aria-hidden="true" /><p>{t('search.consent')}</p>
              <Button onClick={detect}>{t('postRequest.allow')}</Button>
              <Button variant="outline" onClick={() => setGeo('manual')}>{t('postRequest.notNow')}</Button>
            </div>
          )}
          {geo === 'locating' && <p className="note"><LocateFixed size={18} aria-hidden="true" />{t('postRequest.locating')}</p>}
          {geo === 'denied' && <p className="note">{t('postRequest.locationDenied')}</p>}
          {geo === 'unavailable' && <p className="note">{t('postRequest.locationUnavailable')}</p>}
          <Suspense fallback={<div className="location-map map">{t('common.loading')}</div>}>
            <LocationMap position={position} focus={focus} onChange={choose} label={t('search.mapHint')} />
          </Suspense>
          <small className="hint">{position ? t('search.locationChosen') : t('search.mapHint')}</small>
          {geo !== 'ask' && geo !== 'locating' && (
            <Button variant="soft" onClick={detect}><LocateFixed size={18} aria-hidden="true" />{t('postRequest.useMyLocation')}</Button>
          )}
          {errors.location && <p className="form-error" role="alert">{errors.location}</p>}
        </div>
      </div>
    </form>
  )
}

export default function SearchWorkers() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const search = useMemo(() => readSearch(params), [params])
  const { status, data: trades, error, retry } = useLoad(loadTrades)

  const runSearch = ({ tradeId, latitude, longitude, radiusKm }) => {
    setParams({ trade: String(tradeId), lat: latitude.toFixed(6), lng: longitude.toFixed(6), radius: String(radiusKm) })
    // On phones the results are below the form: bring them into view.
    requestAnimationFrame(() => document.getElementById('search-results')?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
  }

  return (
    <Page title={t('search.title')} subtitle={t('search.subtitle')}>
      {status === 'loading' && <LoadingState />}
      {status === 'error' && <ErrorState error={error} onRetry={retry} />}
      {status === 'ready' && (
        <>
          <SearchForm trades={trades} initial={search} onSearch={runSearch} />
          <div className="section-heading" id="search-results">
            <h2><Wrench size={19} aria-hidden="true" /> {search ? t('search.resultsFor', { trade: trades.find((x) => x.id === search.tradeId)?.name ?? '' }) : t('search.results')}</h2>
            {search && <small className="meta-line"><span><MapPin size={14} aria-hidden="true" />{t('search.closestFirst')}</span></small>}
          </div>
          {search ? <Results search={search} /> : <EmptyState icon={Search} title={t('search.startTitle')} text={t('search.startText')} />}
        </>
      )}
    </Page>
  )
}
