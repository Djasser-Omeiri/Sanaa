import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom'
import { ArrowDown, Bell, ChevronDown, CircleCheck, Clipboard, FilePlus, HelpCircle, House, ImagePlus, LocateFixed, MapPin, MessageSquare, Phone, Plus, Search, Settings, ShieldCheck, Star, User, Wrench, X } from 'lucide-react'
import { Page } from '../components/AppLayout.jsx'
import { Avatar, Badge, Button, Field, LanguagePill, Logo, MapPreview, PhotoSlot, Stars, StatusBadge, Tabs } from '../components/ui.jsx'
import { createRequest, getTrades } from '../api/requests.js'
import { USE_MOCK_AUTH } from '../api/auth.js'
import { portfolio, requests, reviews, trades, workers } from '../data/mock.js'
import { buildRequestFormData, checkPhotos, MAX_PHOTOS, mapServerErrors, validateRequestForm } from '../utils/requestForm.js'

// The map library is big, so it is loaded only when the "Post a request" page opens.
const LocationMap = lazy(() => import('../components/LocationMap.jsx'))

const findById = (list, id) => list.find((item) => item.id === Number(id)) ?? list[0]

export function ClientHub() {
  const actions = [
    [Search, 'Search Workers', 'Find qualified workers for your needs', 'Search Now', '/client/workers'],
    [FilePlus, 'Post a Request', 'Publish your job request', 'Post Request', '/client/requests/new'],
    [Clipboard, 'Follow Requests', 'Track the status of your job requests', 'View Requests', '/client/requests'],
  ]
  const quick = [[User, 'My Profile'], [Bell, 'Notifications'], [MessageSquare, 'Messages'], [HelpCircle, 'Help & Support'], [Settings, 'Settings']]
  return (
    <Page title="Client Hub">
      <section className="banner"><div><h2>Welcome to SANAA 👋</h2><p>Find skilled workers near you and manage your requests easily</p></div><Wrench size={92} /></section>
      <div className="grid-3">
        {actions.map(([Icon, title, text, cta, to]) => (
          <article className="card action-card" key={title}><Icon size={44} /><h3>{title}</h3><p>{text}</p><Button to={to}>{cta} →</Button></article>
        ))}
      </div>
      <h2 className="section-title">Quick Access</h2>
      <div className="quick-grid">{quick.map(([Icon, label]) => <button type="button" className="card" key={label}><Icon size={38} />{label}</button>)}</div>
    </Page>
  )
}

export function BrowseWorkers() {
  const [query, setQuery] = useState('')
  const [trade, setTrade] = useState('')
  const found = workers.filter((worker) => (!trade || worker.trade === trade) && worker.name.toLowerCase().includes(query.toLowerCase()))
  return (
    <div className="browse">
      <header className="browse-nav">
        <Link to="/client"><Logo /></Link>
        <div><LanguagePill /><User size={28} /><Button to="/client"><House size={18} />Client Hub</Button></div>
      </header>
      <h1>Browse / Search Workers</h1>
      <p>Search for skilled workers and find the nearest professional for your needs.</p>
      <div className="filters">
        <label className="filter"><Search size={22} /><input placeholder="Search workers..." aria-label="Search workers" value={query} onChange={(event) => setQuery(event.target.value)} /></label>
        <label className="filter"><Settings size={22} /><select aria-label="Select Trade" value={trade} onChange={(event) => setTrade(event.target.value)}><option value="">Select Trade</option>{trades.map((item) => <option key={item}>{item}</option>)}</select></label>
        <span className="filter"><MapPin size={22} />Distance<ChevronDown size={20} /></span>
        <span className="filter"><ArrowDown size={20} />sort by proximity<ChevronDown size={20} /></span>
      </div>
      <h2 className="section-title">Workers Found</h2>
      <div className="stack">
        {found.map((worker) => (
          <Link className="card worker-row" to={`/client/workers/${worker.id}`} key={worker.id}>
            <Avatar initials={worker.initials} size="lg" /><strong>{worker.name}</strong><span><Wrench size={20} />{worker.trade}</span><span><MapPin size={18} />{worker.distance}</span>
          </Link>
        ))}
      </div>
    </div>
  )
}

function PortfolioGrid({ items = portfolio.slice(0, 3) }) {
  return <div className="grid-3">{items.map((post) => <article className="card post-card" key={post.id}><PhotoSlot /><h3>{post.title}</h3><p>{post.description}</p></article>)}</div>
}

function ReviewList() {
  return <div className="grid-2">{reviews.map((review) => <article className="card review" key={review.id}><Avatar initials={review.initials} /><div><strong>{review.name}</strong><Stars value={review.rating} /><p>{review.comment}</p></div></article>)}</div>
}

export function WorkerPublicProfile() {
  const worker = findById(workers, useParams().id)
  return (
    <Page title="Worker’s public profile">
      <section className="profile-banner"><Avatar initials={worker.initials} size="xl" /><div><h2>{worker.name}</h2><p><Wrench size={17} />{worker.trade}</p><p><MapPin size={17} />{worker.area}</p><p><Star size={17} />{worker.score} ({worker.reviews} reviews)</p></div></section>
      <h2 className="section-title">Approved Portfolio Posts</h2>
      <PortfolioGrid items={portfolio.map((post) => ({ ...post, status: 'approved' }))} />
      <h2 className="section-title">Ratings & Reviews</h2>
      <ReviewList />
    </Page>
  )
}

// Task E1.2: post a job request (FP2) with trade, description, 0 to 3 photos and the location,
// detected automatically after consent or chosen on the map (FC2). Calls POST /requests (C1.2).
export function PostRequest() {
  const { t } = useTranslation()
  const [tradeOptions, setTradeOptions] = useState([]) // real trades from GET /trades
  const [tradesFailed, setTradesFailed] = useState(false)
  const [form, setForm] = useState({ tradeId: '', description: '', generalArea: '' })
  const [photos, setPhotos] = useState([]) // [{ file, url }]
  const [position, setPosition] = useState(null) // { lat, lng } chosen on the map
  const [focus, setFocus] = useState(null) // where the map should jump after "use my location"
  const [geo, setGeo] = useState('ask') // ask | locating | located | denied | unavailable | manual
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
    const { accepted, error } = checkPhotos(photos, Array.from(event.target.files))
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

  return (
    <Page title={t('postRequest.title')} subtitle={t('postRequest.subtitle')}>
      <form className="card form-grid" onSubmit={submit} noValidate>
        <div className="stack">
          {USE_MOCK_AUTH && <p className="note"><ShieldCheck size={18} />{t('postRequest.mockNote')}</p>}
          <Field label={t('postRequest.trade')}>
            <select value={form.tradeId} onChange={update('tradeId')} aria-invalid={Boolean(errors.tradeId)}>
              <option value="" disabled>{t('postRequest.selectTrade')}</option>
              {tradeOptions.map((trade) => <option key={trade.id} value={trade.id}>{trade.name}</option>)}
            </select>
            {tradesFailed && <small className="field-error">{t('postRequest.tradesError')}</small>}
            {error('tradeId')}
          </Field>
          <Field label={t('postRequest.description')}>
            <textarea rows="5" maxLength={2000} value={form.description} onChange={update('description')} placeholder={t('postRequest.descriptionPlaceholder')} aria-invalid={Boolean(errors.description)} />
            {error('description')}
          </Field>
          <div className="field">
            <span>{t('postRequest.photos')}</span>
            <small className="hint">{t('postRequest.photosHint')}</small>
            <div className="photo-row">
              {photos.map((photo) => (
                <div className="photo-slot photo-preview" key={photo.url}>
                  <img src={photo.url} alt={photo.file.name} />
                  <button type="button" className="photo-remove" onClick={() => removePhoto(photo.url)} aria-label={t('postRequest.removePhoto')}><X size={16} /></button>
                </div>
              ))}
              {photos.length < MAX_PHOTOS && (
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
            <input maxLength={120} value={form.generalArea} onChange={update('generalArea')} placeholder={t('postRequest.generalAreaPlaceholder')} aria-invalid={Boolean(errors.generalArea)} />
            {error('generalArea')}
          </Field>
          <p className="note"><ShieldCheck size={18} />{t('postRequest.privacyNote')}</p>
        </div>

        {formError && <p className="alert" role="alert">{formError}</p>}
        <div className="form-actions">
          <Button variant="outline" to="/client/requests">{t('postRequest.cancel')}</Button>
          <Button type="submit" disabled={sending}>{sending ? t('postRequest.publishing') : t('postRequest.publish')}</Button>
        </div>
      </form>
    </Page>
  )
}

export function MyRequests() {
  const [filter, setFilter] = useState('all')
  const shown = requests.filter((request) => filter === 'all' || request.status === filter)
  return (
    <Page title="My Job Requests" subtitle="Follow your requests and their applicants." actions={<Button to="/client/requests/new"><Plus size={18} />Post request</Button>}>
      <Tabs value={filter} onChange={setFilter} options={[['all', 'All'], ['open', 'Open'], ['worker_confirmed', 'Worker confirmed'], ['completed', 'Completed']]} />
      <div className="stack">
        {shown.map((request) => (
          <article className="card list-card" key={request.id}>
            <div><h3>{request.trade} <StatusBadge status={request.status} /></h3><p>{request.description}</p><small><MapPin size={14} />{request.area} · {request.date}</small></div>
            <div className="list-side"><span>{request.applicants} applicants</span><Button to={`/client/requests/${request.id}`}>View</Button></div>
          </article>
        ))}
      </div>
    </Page>
  )
}

export function RequestDetail() {
  const { id } = useParams()
  const request = findById(requests, id)
  const [confirmedId, setConfirmedId] = useState(null)
  return (
    <Page title="Request detail" subtitle="Review the request and choose a worker." back={{ to: '/client/requests', label: 'My requests' }}>
      <section className="card detail-split">
        <div><h3>{request.trade} <StatusBadge status={request.status} /></h3><p>{request.description}</p><small><MapPin size={14} />{request.area} · {request.date}</small><div className="photo-row"><PhotoSlot /><PhotoSlot /><PhotoSlot /></div></div>
        <MapPreview />
      </section>
      <div className="section-heading"><h2>Applicants ({workers.length})</h2><small><ShieldCheck size={15} />Phone numbers are visible only to you</small></div>
      <div className="stack">
        {workers.map((worker) => (
          <article className="card list-card" key={worker.id}>
            <div className="person"><Avatar initials={worker.initials} /><div><strong>{worker.name}</strong> <Badge>{worker.trade}</Badge><Stars value={worker.score} /><small><Phone size={14} />{worker.phone}</small></div></div>
            <div className="list-side row"><Button variant="outline" to={`/client/requests/${request.id}/applicants/${worker.id}`}>View profile</Button><Button variant={confirmedId === worker.id ? 'success' : 'primary'} onClick={() => setConfirmedId(worker.id)}>{confirmedId === worker.id ? 'Confirmed' : 'Confirm'}</Button></div>
          </article>
        ))}
      </div>
      <div className="form-actions"><Button variant="navy">Mark job completed</Button><Button variant="outline" to={`/client/requests/${request.id}/review`}>Rate worker</Button></div>
    </Page>
  )
}

export function ApplicantProfile() {
  const { id, applicantId } = useParams()
  const worker = findById(workers, applicantId)
  return (
    <Page title="Worker profile" subtitle="Applicant for your request." back={{ to: `/client/requests/${id}`, label: 'Back to applicants' }}>
      <section className="card list-card">
        <div className="person"><Avatar initials={worker.initials} size="lg" /><div><strong>{worker.name}</strong> <Badge>{worker.trade}</Badge><Stars value={worker.score} /><small><MapPin size={14} />{worker.distance}</small></div></div>
        <div className="list-side row"><Button variant="outline"><Phone size={16} />{worker.phone}</Button><Button>Confirm this worker</Button></div>
      </section>
      <h2 className="section-title">Approved portfolio posts</h2>
      <PortfolioGrid />
      <h2 className="section-title">Ratings & reviews</h2>
      <ReviewList />
    </Page>
  )
}

// The location is now chosen inside the "Post a job request" form (task E1.2).
export function LocationPicker() {
  return <Navigate to="/client/requests/new" replace />
}

export function RateReview() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [rating, setRating] = useState(4)
  const close = () => navigate(`/client/requests/${id}`)
  return (
    <div className="overlay">
      <form className="modal center" role="dialog" aria-modal="true" aria-labelledby="review-title" onSubmit={(event) => { event.preventDefault(); close() }}>
        <Avatar initials="AB" size="lg" />
        <h2 id="review-title">Rate Ahmed Belkacem</h2>
        <p>Plumber · Kitchen sink repair</p>
        <div className="rating-input">{[1, 2, 3, 4, 5].map((n) => <button type="button" key={n} aria-label={`${n} stars`} onClick={() => setRating(n)}><Star size={34} fill={n <= rating ? 'currentColor' : 'none'} /></button>)}</div>
        <Field label="Comment (optional)"><textarea rows="4" placeholder="Share your experience..." /></Field>
        <div className="form-actions"><Button variant="outline" onClick={close}>Cancel</Button><Button type="submit">Submit review</Button></div>
      </form>
    </div>
  )
}
