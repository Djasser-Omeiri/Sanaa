import { lazy, Suspense, useMemo, useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Briefcase, Info, LocateFixed, MapPin, Radar, ShieldCheck } from 'lucide-react'
import { getMyProfile, saveMyProfile } from '../../api/workers.js'
import { Page } from '../../components/AppLayout.jsx'
import { ErrorState, FormAlert, LoadingState } from '../../components/StatusViews.jsx'
import { Button, RangeSlider } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'
import { loadTrades } from '../../hooks/useTrades.js'
import { formatCoordinates } from '../../utils/format.js'

const WorkAreaMap = lazy(() => import('../../components/WorkAreaMap.jsx'))

const RADIUS_MIN = 1
const RADIUS_SCALE_MAX = 100 // the slider's range; the backend only requires at least 1 km
const DEFAULT_RADIUS = 10 // same default as WorkerProfile.search_radius_km

// Backend field -> form field, so API validation errors show next to the right input.
const FIELD_NAMES = { bio: 'bio', trade_ids: 'trades', base_latitude: 'location', base_longitude: 'location', search_radius_km: 'radiusKm' }

// Mirrors the WorkerProfile rules (B1.1): at least one trade, a base location and a radius of 1 km or more.
// Returns { field: translation key }.
function validateProfile({ tradeIds, latitude, longitude, radiusKm }) {
  const errors = {}
  if (!tradeIds.length) errors.trades = 'profileForm.errors.trades'
  const lat = Number(latitude)
  const lng = Number(longitude)
  if (String(latitude).trim() === '' || String(longitude).trim() === '') errors.location = 'profileForm.errors.location'
  else if (!Number.isFinite(lat) || !Number.isFinite(lng) || lat < -90 || lat > 90 || lng < -180 || lng > 180) {
    errors.location = 'profileForm.errors.locationRange'
  }
  if (!(radiusKm >= RADIUS_MIN)) errors.radiusKm = 'profileForm.errors.radius'
  return errors
}

function initialValues(profile) {
  if (!profile) return { bio: '', tradeIds: [], latitude: '', longitude: '', radiusKm: DEFAULT_RADIUS }
  return {
    bio: profile.bio,
    tradeIds: profile.trades.map((trade) => trade.id),
    latitude: String(Number(profile.base_latitude)),
    longitude: String(Number(profile.base_longitude)),
    radiusKm: profile.search_radius_km,
  }
}

const loadForm = async () => {
  const [trades, profile] = await Promise.all([loadTrades(), getMyProfile()])
  return { trades, profile }
}

function ProfileFormBody({ editing, trades, profile }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [values, setValues] = useState(() => initialValues(profile))
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [locating, setLocating] = useState(false)
  const [locationNote, setLocationNote] = useState('')

  // Changing a field clears its error; latitude and longitude share the location error.
  const set = (field, value) => {
    setValues((current) => ({ ...current, [field]: value }))
    setErrors((current) => ({ ...current, [['latitude', 'longitude'].includes(field) ? 'location' : field]: undefined }))
  }
  // Tapping the map, dragging the pin or "use my location" all set the base location.
  const choosePosition = ({ lat, lng }) => {
    setValues((current) => ({ ...current, latitude: lat.toFixed(6), longitude: lng.toFixed(6) }))
    setErrors((current) => ({ ...current, location: undefined }))
  }
  const toggleTrade = (id) => set('tradeIds', values.tradeIds.includes(id) ? values.tradeIds.filter((item) => item !== id) : [...values.tradeIds, id])

  function detectLocation() {
    if (!navigator.geolocation) {
      setLocationNote('profileForm.noGeo')
      return
    }
    setLocating(true)
    setLocationNote('')
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        choosePosition({ lat: coords.latitude, lng: coords.longitude })
        setLocating(false)
      },
      () => {
        setLocationNote('profileForm.geoFailed')
        setLocating(false)
      },
      { enableHighAccuracy: true, timeout: 10000 },
    )
  }

  async function submit(event) {
    event.preventDefault()
    const found = validateProfile(values)
    setErrors(Object.fromEntries(Object.entries(found).map(([field, key]) => [field, t(key, { min: RADIUS_MIN })])))
    setFormError('')
    if (Object.keys(found).length) return
    setSubmitting(true)
    try {
      await saveMyProfile(values, { create: !editing })
      navigate('/worker/profile', { state: { notice: editing ? 'profile.notices.updated' : 'profile.notices.created' } })
    } catch (error) {
      const fieldErrors = {}
      Object.entries(error.fields ?? {}).forEach(([name, message]) => {
        if (FIELD_NAMES[name]) fieldErrors[FIELD_NAMES[name]] = message
      })
      setErrors(fieldErrors)
      setFormError(Object.keys(fieldErrors).length ? t('common.fixFields') : error.message)
      setSubmitting(false)
    }
  }

  const hasLocation = String(values.latitude).trim() !== '' && String(values.longitude).trim() !== ''
  const validLocation = hasLocation && Number.isFinite(Number(values.latitude)) && Number.isFinite(Number(values.longitude))
  const sliderMax = Math.max(RADIUS_SCALE_MAX, values.radiusKm)
  const position = useMemo(() => (validLocation ? [Number(values.latitude), Number(values.longitude)] : null), [validLocation, values.latitude, values.longitude])

  return (
    <form className="worker-form" onSubmit={submit} noValidate>
      <FormAlert>{formError}</FormAlert>
      <div className="form-layout">
        <section className="card form-card form-about" aria-labelledby="about-title">
          <h2 id="about-title"><Briefcase size={19} aria-hidden="true" />{t('profileForm.about')}</h2>

          <fieldset className="trade-picker">
            <legend>{t('profileForm.trades')} <span className="required">*</span></legend>
            <p className="field-hint">{t('profileForm.tradesHint')}</p>
            <div>
              {trades.map((trade) => (
                <label key={trade.id} className={values.tradeIds.includes(trade.id) ? 'selected' : ''}>
                  <input type="checkbox" checked={values.tradeIds.includes(trade.id)} onChange={() => toggleTrade(trade.id)} />
                  {trade.name}
                </label>
              ))}
            </div>
            {errors.trades && <p className="form-error" role="alert">{errors.trades}</p>}
          </fieldset>

          <div className={`field ${errors.bio ? 'invalid' : ''}`}>
            <label htmlFor="bio">{t('profileForm.bio')}</label>
            <textarea id="bio" dir="auto" rows="6" placeholder={t('profileForm.bioPlaceholder')} value={values.bio} onChange={(event) => set('bio', event.target.value)} aria-invalid={Boolean(errors.bio)} />
            {errors.bio && <p className="form-error">{errors.bio}</p>}
          </div>
        </section>

        <section className="card form-card form-area" aria-labelledby="area-title">
          <h2 id="area-title"><MapPin size={19} aria-hidden="true" />{t('profileForm.workArea')}</h2>

          <div className="consent-note">
            <ShieldCheck size={20} aria-hidden="true" />
            <p>{t('profileForm.consent')}</p>
          </div>
          <Button variant="soft" onClick={detectLocation} disabled={locating}>
            <LocateFixed size={18} aria-hidden="true" />{locating ? t('profileForm.detecting') : t('profileForm.useLocation')}
          </Button>
          {locationNote && <p className="form-error" role="alert">{t(locationNote)}</p>}

          <Suspense fallback={<div className="location-map map">{t('common.loading')}</div>}>
            <WorkAreaMap position={position} radiusKm={values.radiusKm} onChange={choosePosition} label={t('profileForm.mapLabel', { count: values.radiusKm })} />
          </Suspense>
          <div className="map-meta">
            <small className={`map-hint ${errors.location ? 'invalid' : ''}`}>
              <MapPin size={14} aria-hidden="true" />
              {validLocation ? <span dir="ltr">{formatCoordinates(values.latitude, values.longitude)}</span> : t('profileForm.mapHint')}
            </small>
            {validLocation && <small className="field-hint">{t('profileForm.mapAdjust')}</small>}
          </div>
          {errors.location && <p className="form-error" role="alert">{errors.location}</p>}

          <div className="radius-control">
            <label htmlFor="radius"><Radar size={16} aria-hidden="true" />{t('profile.radius')} <b>{t('common.km', { count: values.radiusKm })}</b></label>
            <RangeSlider id="radius" min={RADIUS_MIN} max={sliderMax} value={values.radiusKm} onChange={(value) => set('radiusKm', value)} />
            <div className="range-scale" aria-hidden="true"><span>{t('common.km', { count: RADIUS_MIN })}</span><span>{t('common.km', { count: sliderMax })}</span></div>
            {errors.radiusKm && <p className="form-error">{errors.radiusKm}</p>}
          </div>
        </section>

        {/* wide screens: the buttons sit under "About you" and the note spans both cards; phones: note, then buttons */}
        <div className="form-footer profile-actions">
          <Button variant="outline" to="/worker/profile">{t('common.cancel')}</Button>
          <Button type="submit" disabled={submitting}>{submitting ? t('common.saving') : editing ? t('profileForm.save') : t('profile.createButton')}</Button>
        </div>
        <p className="note profile-note"><Info size={18} aria-hidden="true" />{t('profileForm.scoreNote')}</p>
      </div>
    </form>
  )
}

export default function ProfileForm({ mode }) {
  const { t } = useTranslation()
  const editing = mode === 'edit'
  const { status, data, error, retry } = useLoad(loadForm)

  // The profile is created once: create -> edit when it exists, edit -> create when it does not.
  if (status === 'ready' && !editing && data.profile) return <Navigate to="/worker/profile/edit" replace />
  if (status === 'ready' && editing && !data.profile) return <Navigate to="/worker/profile/create" replace />

  return (
    <Page
      title={editing ? t('profileForm.editTitle') : t('profileForm.createTitle')}
      subtitle={editing ? t('profileForm.editSubtitle') : t('profileForm.createSubtitle')}
      back={{ to: '/worker/profile', label: t('profileForm.back') }}
    >
      {status === 'loading' && <LoadingState />}
      {status === 'error' && <ErrorState error={error} onRetry={retry} />}
      {status === 'ready' && <ProfileFormBody editing={editing} trades={data.trades} profile={data.profile} />}
    </Page>
  )
}
