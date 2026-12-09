import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate, useNavigate, useParams } from 'react-router-dom'
import { CircleCheck, CircleX, ImagePlus, LocateFixed, Lock, ShieldCheck, X } from 'lucide-react'
import { Page } from '../components/AppLayout.jsx'
import { EmptyState, ErrorState, LoadingState } from '../components/StatusViews.jsx'
import { Button, Field } from '../components/ui.jsx'
import { mediaUrl } from '../api/client.js'
import { createRequest, getRequest, getTrades, updateRequest } from '../api/requests.js'
import { useLoad } from '../hooks/useLoad.js'
import { canEditRequest, moderationOf } from '../utils/moderation.js'
import { buildRequestFormData, checkPhotos, MAX_PHOTOS, mapServerErrors, validateRequestForm } from '../utils/requestForm.js'

// The map library is big, so it is loaded only when the "Post a request" page opens.
const LocationMap = lazy(() => import('../components/LocationMap.jsx'))

// The request form, to post a new request (E1.2) or, with `existing`, to edit a request that is
// waiting for approval or was rejected and send it again to the staff (request moderation).
function RequestFormBody({ existing = null }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const editing = Boolean(existing)
  const [tradeOptions, setTradeOptions] = useState([]) // real trades from GET /trades
  const [tradesFailed, setTradesFailed] = useState(false)
  const [form, setForm] = useState(() => (editing
    ? { tradeId: String(existing.trade_id), description: existing.description, generalArea: existing.general_area }
    : { tradeId: '', description: '', generalArea: '' }))
  const [photos, setPhotos] = useState([]) // new photos [{ file, url }]
  const [keptPhotos, setKeptPhotos] = useState(() => existing?.photos ?? []) // photos already saved
  const [position, setPosition] = useState(() => (editing ? { lat: Number(existing.latitude), lng: Number(existing.longitude) } : null)) // { lat, lng } chosen on the map
  const [focus, setFocus] = useState(null) // where the map should jump after "use my location"
  const [geo, setGeo] = useState(editing ? 'manual' : 'ask') // ask | locating | located | denied | unavailable | manual
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [sending, setSending] = useState(false)
  const [created, setCreated] = useState(null)
  const previews = useRef([])

  useEffect(() => {
    let active = true
    getTrades()
      .then((data) => active && setTradeOptions(data))
      .catch(() => active && setTradesFailed(true))
    return () => { active = false }
  }, [])

  // Free the photo previews when the page closes.
  useEffect(() => () => previews.current.forEach((url) => URL.revokeObjectURL(url)), [])

  const update = (field) => (event) => {
    setForm((current) => ({ ...current, [field]: event.target.value }))
    setErrors((current) => ({ ...current, [field]: undefined }))
  }

  const choosePosition = (latlng) => {
    setPosition({ lat: latlng.lat, lng: latlng.lng })
    setErrors((current) => ({ ...current, location: undefined }))
  }

  // Asked only after the client clicks "Allow" (consent, FC2).
  const detectLocation = () => {
    if (!navigator.geolocation) return setGeo('unavailable')
    setGeo('locating')
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        const found = { lat: coords.latitude, lng: coords.longitude }
        choosePosition(found)
        setFocus(found)
        setGeo('located')
      },
      (error) => setGeo(error.code === error.PERMISSION_DENIED ? 'denied' : 'unavailable'),
      { enableHighAccuracy: true, timeout: 10000 },
    )
  }

  const addPhotos = (event) => {
    const { accepted, error } = checkPhotos([...keptPhotos, ...photos], Array.from(event.target.files))
    event.target.value = '' // so the same file can be chosen again after removing it
    const added = accepted.map((file) => ({ file, url: URL.createObjectURL(file) }))
    previews.current.push(...added.map((photo) => photo.url))
    setPhotos((current) => [...current, ...added])
    setErrors((current) => ({ ...current, photos: error ? t(error.key, { name: error.name }) : undefined }))
  }

  const removePhoto = (url) => {
    URL.revokeObjectURL(url)
    setPhotos((current) => current.filter((photo) => photo.url !== url))
  }

  const submit = async (event) => {
    event.preventDefault()
    setFormError('')
    const values = { ...form, position, photos: photos.map((photo) => photo.file) }
    const problems = validateRequestForm(values)
    if (Object.keys(problems).length) {
      setErrors(Object.fromEntries(Object.entries(problems).map(([field, key]) => [field, t(key)])))
      return
    }
    setSending(true)
    try {
      if (editing) {
        await updateRequest(existing.id, buildRequestFormData(values, keptPhotos.map((photo) => photo.id)))
        navigate(`/client/requests/${existing.id}`, { state: { notice: 'requestModeration.notices.resent' } })
        return
      }
      setCreated(await createRequest(buildRequestFormData(values)))
    } catch (error) {
      setErrors(mapServerErrors(error.fields))
      setFormError(error.message)
    } finally {
      setSending(false)
    }
  }

  const reset = () => {
    photos.forEach((photo) => URL.revokeObjectURL(photo.url))
    setForm({ tradeId: '', description: '', generalArea: '' })
    setPhotos([])
    setPosition(null)
    setGeo('ask')
    setErrors({})
    setCreated(null)
  }

  if (created) {
    return (
      <Page title={t('postRequest.title')}>
        <section className="card stack center-card">
          <CircleCheck size={48} className="success-icon" />
          <h2>{t('postRequest.successTitle')}</h2>
          <p>{t('postRequest.successText', { area: created.general_area })}</p>
          <div className="form-actions">
            <Button variant="outline" onClick={reset}>{t('postRequest.postAnother')}</Button>
            <Button to="/client/requests">{t('postRequest.viewRequests')}</Button>
          </div>
        </section>
      </Page>
    )
  }

  const error = (field) => errors[field] && <small className="field-error" role="alert">{errors[field]}</small>
  const photoCount = keptPhotos.length + photos.length

  return (
    <Page
      title={editing ? t('requestModeration.editTitle') : t('postRequest.title')}
      subtitle={editing ? t('requestModeration.editSubtitle') : t('postRequest.subtitle')}
      back={editing ? { to: `/client/requests/${existing.id}`, label: t('requestModeration.backToRequest') } : undefined}
    >
      {editing && moderationOf(existing) === 'rejected' && existing.rejection_reason && (
        <div className="rejection-banner">
          <CircleX size={20} aria-hidden="true" />
          <div><b>{t('requestModeration.rejectedTitle')}</b><p><bdi>{existing.rejection_reason}</bdi></p></div>
        </div>
      )}
      <form className="card form-grid" onSubmit={submit} noValidate>
        <div className="stack">
          <Field label={t('postRequest.trade')}>
            <select value={form.tradeId} onChange={update('tradeId')} aria-invalid={Boolean(errors.tradeId)}>
              <option value="" disabled>{t('postRequest.selectTrade')}</option>
              {tradeOptions.map((trade) => <option key={trade.id} value={trade.id}>{trade.name}</option>)}
            </select>
            {tradesFailed && <small className="field-error">{t('postRequest.tradesError')}</small>}
            {error('tradeId')}
          </Field>
          <Field label={t('postRequest.description')}>
            <textarea dir="auto" rows="5" maxLength={2000} value={form.description} onChange={update('description')} placeholder={t('postRequest.descriptionPlaceholder')} aria-invalid={Boolean(errors.description)} />
            {error('description')}
          </Field>
          <div className="field">
            <span>{t('postRequest.photos')}</span>
            <small className="hint">{t('postRequest.photosHint')}</small>
            <div className="photo-row">
              {keptPhotos.map((photo, index) => (
                <div className="photo-slot photo-preview" key={`kept-${photo.id}`}>
                  <img src={mediaUrl(photo.image)} alt={t('postForm.photoNumber', { number: index + 1 })} />
                  <button type="button" className="photo-remove" onClick={() => setKeptPhotos((current) => current.filter((item) => item.id !== photo.id))} aria-label={t('postRequest.removePhoto')}><X size={16} /></button>
                </div>
              ))}
              {photos.map((photo) => (
                <div className="photo-slot photo-preview" key={photo.url}>
                  <img src={photo.url} alt={photo.file.name} />
                  <button type="button" className="photo-remove" onClick={() => removePhoto(photo.url)} aria-label={t('postRequest.removePhoto')}><X size={16} /></button>
                </div>
              ))}
              {photoCount < MAX_PHOTOS && (
                <label className="photo-slot photo-add">
                  <ImagePlus size={24} /><span>{t('postRequest.addPhoto')}</span>
                  <input type="file" accept="image/jpeg,image/png,image/webp" multiple hidden onChange={addPhotos} />
                </label>
              )}
            </div>
            {error('photos')}
          </div>
        </div>

        <div className="stack">
          <div className="field">
            <span>{t('postRequest.location')}</span>
            {geo === 'ask' && (
              <div className="consent">
                <ShieldCheck size={22} /><p>{t('postRequest.consentText')}</p>
                <Button onClick={detectLocation}>{t('postRequest.allow')}</Button>
                <Button variant="outline" onClick={() => setGeo('manual')}>{t('postRequest.notNow')}</Button>
              </div>
            )}
            {geo === 'locating' && <p className="note"><LocateFixed size={18} />{t('postRequest.locating')}</p>}
            {geo === 'denied' && <p className="note">{t('postRequest.locationDenied')}</p>}
            {geo === 'unavailable' && <p className="note">{t('postRequest.locationUnavailable')}</p>}
            <Suspense fallback={<div className="location-map map">{t('common.loading')}</div>}>
              <LocationMap position={position} focus={focus} onChange={choosePosition} label={t('postRequest.mapHint')} />
            </Suspense>
            <small className="hint">{position ? t('postRequest.locationChosen') : t('postRequest.mapHint')}</small>
            {geo !== 'ask' && geo !== 'locating' && (
              <Button variant="soft" onClick={detectLocation}><LocateFixed size={18} />{t('postRequest.useMyLocation')}</Button>
            )}
            {error('location')}
          </div>
          <Field label={t('postRequest.generalArea')}>
            <input dir="auto" maxLength={120} value={form.generalArea} onChange={update('generalArea')} placeholder={t('postRequest.generalAreaPlaceholder')} aria-invalid={Boolean(errors.generalArea)} />
            {error('generalArea')}
          </Field>
          <p className="note"><ShieldCheck size={18} />{t('postRequest.privacyNote')}</p>
        </div>

        {formError && <p className="alert" role="alert">{formError}</p>}
        {editing && <p className="note review-note"><ShieldCheck size={18} />{t('requestModeration.resendNote')}</p>}
        <div className="form-actions">
          <Button variant="outline" to={editing ? `/client/requests/${existing.id}` : '/client/requests'}>{t('postRequest.cancel')}</Button>
          <Button type="submit" disabled={sending}>
            {sending
              ? (editing ? t('requestModeration.resending') : t('postRequest.publishing'))
              : (editing ? t('requestModeration.resend') : t('postRequest.publish'))}
          </Button>
        </div>
      </form>
    </Page>
  )
}

export function PostRequest() {
  return <RequestFormBody />
}

// GET requests/{id} as the owner, then the same form filled in. Only a request that staff have not
// approved yet (pending) or rejected can be changed; saving sends it back to the staff.
export function EditRequest() {
  const { t } = useTranslation()
  const { id } = useParams()
  const loader = useCallback(() => getRequest(id), [id])
  const { status, data, error, retry } = useLoad(loader)

  if (status === 'loading') return <Page title={t('requestModeration.editTitle')}><LoadingState /></Page>
  if (status === 'error') {
    return <Page title={t('requestModeration.editTitle')}><ErrorState error={error} onRetry={error?.status >= 500 || !error?.status ? retry : undefined} /></Page>
  }
  if (data.view !== 'owner') return <Page title={t('requestModeration.editTitle')}><ErrorState error={{ message: t('ownerRequest.notYours') }} /></Page>
  if (!canEditRequest(data)) {
    return (
      <Page title={t('requestModeration.editTitle')} back={{ to: `/client/requests/${id}`, label: t('requestModeration.backToRequest') }}>
        <EmptyState icon={Lock} title={t('requestModeration.lockedTitle')} text={t('requestModeration.lockedText')} action={<Button variant="soft" to={`/client/requests/${id}`}>{t('requestModeration.backToRequest')}</Button>} />
      </Page>
    )
  }
  return <RequestFormBody key={data.id} existing={data} />
}

// The location is now chosen inside the "Post a job request" form (task E1.2).
export function LocationPicker() {
  return <Navigate to="/client/requests/new" replace />
}
