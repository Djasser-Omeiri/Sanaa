import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { Briefcase, Info, LocateFixed, MapPin, Radar, ShieldCheck } from 'lucide-react'
import { getMyProfile, listTrades, saveMyProfile } from '../../api/workers.js'
import { Page } from '../../components/AppLayout.jsx'
import { Button } from '../../components/ui.jsx'
import { formatCoordinates } from './format.js'
import { ErrorState, FormAlert, LoadingState } from './StatusViews.jsx'
import { useLoad } from './useLoad.js'

const RADIUS_MIN = 1
const RADIUS_SCALE_MAX = 100 // the slider's range; the backend only requires at least 1 km
const DEFAULT_RADIUS = 10 // same default as WorkerProfile.search_radius_km

// Backend field -> form field, so API validation errors show next to the right input.
const FIELD_NAMES = { bio: 'bio', trade_ids: 'trades', base_latitude: 'location', base_longitude: 'location', search_radius_km: 'radiusKm' }

// Mirrors the WorkerProfile rules (B1.1): at least one trade, a base location and a radius of 1 km or more.
function validateProfile({ tradeIds, latitude, longitude, radiusKm }) {
  const errors = {}
  if (!tradeIds.length) errors.trades = 'Choose at least one trade.'
  const lat = Number(latitude)
  const lng = Number(longitude)
  if (String(latitude).trim() === '' || String(longitude).trim() === '') errors.location = 'Set your base location.'
  else if (!Number.isFinite(lat) || !Number.isFinite(lng) || lat < -90 || lat > 90 || lng < -180 || lng > 180) {
    errors.location = 'Latitude must be between -90 and 90, longitude between -180 and 180.'
  }
  if (!(radiusKm >= RADIUS_MIN)) errors.radiusKm = `Choose a radius of at least ${RADIUS_MIN} km.`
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
  const [trades, profile] = await Promise.all([listTrades(), getMyProfile()])
  return { trades, profile }
}

function ProfileFormBody({ editing, trades, profile }) {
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
  const toggleTrade = (id) => set('tradeIds', values.tradeIds.includes(id) ? values.tradeIds.filter((item) => item !== id) : [...values.tradeIds, id])

  function detectLocation() {
    if (!navigator.geolocation) {
      setLocationNote('Location is not available on this device. Enter it manually below.')
      return
    }
    setLocating(true)
    setLocationNote('')
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setValues((current) => ({ ...current, latitude: coords.latitude.toFixed(6), longitude: coords.longitude.toFixed(6) }))
        setErrors((current) => ({ ...current, location: undefined }))
        setLocating(false)
      },
      () => {
        setLocationNote('We could not get your location. Allow location access or enter it manually below.')
        setLocating(false)
      },
      { timeout: 10000 },
    )
  }

  async function submit(event) {
    event.preventDefault()
    const found = validateProfile(values)
    setErrors(found)
    setFormError('')
    if (Object.keys(found).length) return
    setSubmitting(true)
    try {
      await saveMyProfile(values, { create: !editing })
      navigate('/worker/profile', { state: { notice: editing ? 'Your profile was updated.' : 'Your profile was created.' } })
    } catch (error) {
      const fieldErrors = {}
      Object.entries(error.fields ?? {}).forEach(([name, message]) => {
        if (FIELD_NAMES[name]) fieldErrors[FIELD_NAMES[name]] = message
      })
      setErrors(fieldErrors)
      setFormError(Object.keys(fieldErrors).length ? 'Please fix the highlighted fields.' : error.message)
      setSubmitting(false)
    }
  }

  const hasLocation = String(values.latitude).trim() !== '' && String(values.longitude).trim() !== ''
  const sliderMax = Math.max(RADIUS_SCALE_MAX, values.radiusKm)
  const circle = 70 + (Math.min(values.radiusKm, RADIUS_SCALE_MAX) / RADIUS_SCALE_MAX) * 220

  return (
    <form className="worker-form" onSubmit={submit} noValidate>
      <FormAlert>{formError}</FormAlert>
      <div className="form-layout">
        <section className="card form-card" aria-labelledby="about-title">
          <h2 id="about-title"><Briefcase size={19} aria-hidden="true" />About you</h2>

          <fieldset className="trade-picker">
            <legend>Your trades <span className="required">*</span></legend>
            <p className="field-hint">You will see requests and appear in searches for these trades.</p>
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
            <label htmlFor="bio">Bio</label>
            <textarea id="bio" rows="6" placeholder="Your experience, the jobs you do best, your working hours..." value={values.bio} onChange={(event) => set('bio', event.target.value)} aria-invalid={Boolean(errors.bio)} />
            {errors.bio && <p className="form-error">{errors.bio}</p>}
          </div>
        </section>

        <section className="card form-card" aria-labelledby="area-title">
          <h2 id="area-title"><MapPin size={19} aria-hidden="true" />Work area</h2>

          <div className="consent-note">
            <ShieldCheck size={20} aria-hidden="true" />
            <p>Your base location is used to match you with nearby requests. Clients never see your exact location.</p>
          </div>
          <Button variant="soft" onClick={detectLocation} disabled={locating}>
            <LocateFixed size={18} aria-hidden="true" />{locating ? 'Detecting…' : 'Use my current location'}
          </Button>
          {locationNote && <p className="form-error" role="alert">{locationNote}</p>}

          <div className="coords">
            <div className="field">
              <label htmlFor="latitude">Latitude</label>
              <input id="latitude" inputMode="decimal" placeholder="36.7213" value={values.latitude} onChange={(event) => set('latitude', event.target.value)} aria-invalid={Boolean(errors.location)} />
            </div>
            <div className="field">
              <label htmlFor="longitude">Longitude</label>
              <input id="longitude" inputMode="decimal" placeholder="3.1876" value={values.longitude} onChange={(event) => set('longitude', event.target.value)} aria-invalid={Boolean(errors.location)} />
            </div>
          </div>
          {errors.location && <p className="form-error" role="alert">{errors.location}</p>}

          <div className="map radius-map" role="img" aria-label={`Search area of ${values.radiusKm} km around your base`}>
            <span className="map-radius" style={{ width: circle, height: circle }} />
            <MapPin className="map-pin" size={32} fill="currentColor" stroke="white" aria-hidden="true" />
            <span className="map-label">{hasLocation && Number.isFinite(Number(values.latitude)) && Number.isFinite(Number(values.longitude)) ? formatCoordinates(values.latitude, values.longitude) : 'No location yet'}</span>
          </div>

          <div className="radius-control">
            <label htmlFor="radius"><Radar size={16} aria-hidden="true" />Search radius <b>{values.radiusKm} km</b></label>
            <input id="radius" type="range" min={RADIUS_MIN} max={sliderMax} value={values.radiusKm} onChange={(event) => set('radiusKm', Number(event.target.value))} />
            <div className="range-scale" aria-hidden="true"><span>{RADIUS_MIN} km</span><span>{sliderMax} km</span></div>
            {errors.radiusKm && <p className="form-error">{errors.radiusKm}</p>}
          </div>
        </section>
      </div>

      <p className="note"><Info size={18} aria-hidden="true" />Your score and reviews are added automatically after clients rate your jobs.</p>
      <div className="form-footer">
        <Button variant="outline" to="/worker/profile">Cancel</Button>
        <Button type="submit" disabled={submitting}>{submitting ? 'Saving…' : editing ? 'Save changes' : 'Create profile'}</Button>
      </div>
    </form>
  )
}

export default function ProfileForm({ mode }) {
  const editing = mode === 'edit'
  const { status, data, error, retry } = useLoad(loadForm)

  // The profile is created once: create -> edit when it exists, edit -> create when it does not.
  if (status === 'ready' && !editing && data.profile) return <Navigate to="/worker/profile/edit" replace />
  if (status === 'ready' && editing && !data.profile) return <Navigate to="/worker/profile/create" replace />

  return (
    <Page
      title={editing ? 'Edit profile' : 'Create your profile'}
      subtitle={editing ? 'Keep your trades, location and radius up to date.' : 'You create your worker profile once, then edit it anytime.'}
      back={{ to: '/worker/profile', label: 'Back to my profile' }}
    >
      {status === 'loading' && <LoadingState />}
      {status === 'error' && <ErrorState error={error} onRetry={retry} />}
      {status === 'ready' && <ProfileFormBody editing={editing} trades={data.trades} profile={data.profile} />}
    </Page>
  )
}
