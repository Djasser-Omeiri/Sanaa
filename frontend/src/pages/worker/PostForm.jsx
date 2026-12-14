import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { AlertCircle, CheckCircle2, FileQuestion, ImageIcon, ImagePlus, Info, RefreshCw, UserRound, X } from 'lucide-react'
import { createPost, getMyProfile, listMyPosts, photoUrl, updatePost } from '../../api/workers.js'
import { Page } from '../../components/AppLayout.jsx'
import { EmptyState, ErrorState, FormAlert, LoadingState } from '../../components/StatusViews.jsx'
import { Button, StatusBadge } from '../../components/ui.jsx'
import { useLoad } from '../../hooks/useLoad.js'

// Same rules as the backend (B2.1): title up to 120 characters, description up to 2000,
// at least 3 photos in JPEG, PNG or WebP, at most 5 MB each.
const MIN_PHOTOS = 3
const MAX_SIZE_MB = 5
const ALLOWED_TYPES = ['image/jpeg', 'image/png', 'image/webp']
const TITLE_MAX = 120
const DESCRIPTION_MAX = 2000
const FIELD_NAMES = { title: 'title', description: 'description', photos: 'photos' }

// A key for each new photo preview. Not crypto.randomUUID(): browsers only have it on secure
// pages (HTTPS or localhost), and the servers serve the app on http://<S1 address> (M6.2),
// where it is missing and every picked photo was dropped.
let nextPhotoKey = 0
const newPhotoKey = () => `new-${Date.now()}-${(nextPhotoKey += 1)}`

function validatePost({ title, description, photos, needsPhotos }, t) {
  const errors = {}
  if (!title.trim()) errors.title = t('postForm.errors.title')
  else if (title.trim().length > TITLE_MAX) errors.title = t('postForm.errors.titleLong', { max: TITLE_MAX })
  if (!description.trim()) errors.description = t('postForm.errors.description')
  else if (description.trim().length > DESCRIPTION_MAX) errors.description = t('postForm.errors.descriptionLong', { max: DESCRIPTION_MAX })
  if (needsPhotos && photos.length < MIN_PHOTOS) errors.photos = t('postForm.errors.photosMin', { min: MIN_PHOTOS, count: photos.length })
  return errors
}

function PhotoUploader({ photos, onAdd, onRemove, rejected, error, label }) {
  const { t } = useTranslation()
  const enough = photos.length >= MIN_PHOTOS
  return (
    <div className="field">
      <div className="photos-head">
        <span id="photos-label">{label} <span className="required">*</span></span>
        <span className={`photo-counter ${enough ? 'ok' : 'short'}`}>
          {enough ? <CheckCircle2 size={14} aria-hidden="true" /> : <AlertCircle size={14} aria-hidden="true" />}
          {t('postForm.minimum', { count: photos.length, min: MIN_PHOTOS })}
        </span>
      </div>
      <p className="field-hint">{t('postForm.photosHint', { mb: MAX_SIZE_MB })}</p>
      <ul className="photo-grid" aria-labelledby="photos-label">
        {photos.map((photo, index) => (
          <li className="photo-tile" key={photo.id}>
            <img src={photo.url} alt={photo.name} />
            {index === 0 && <span className="cover-tag">{t('postForm.cover')}</span>}
            <button type="button" className="remove" aria-label={t('postForm.remove', { name: photo.name })} onClick={() => onRemove(photo.id)}><X size={16} /></button>
          </li>
        ))}
        <li>
          <label className="photo-tile photo-add-tile">
            <ImagePlus size={26} aria-hidden="true" />
            {t('postForm.addPhotos')}
            <input type="file" accept={ALLOWED_TYPES.join(',')} multiple onChange={(event) => { onAdd([...event.target.files]); event.target.value = '' }} />
          </label>
        </li>
      </ul>
      {rejected.length > 0 && (
        <ul className="form-error upload-errors" role="alert">{rejected.map((message) => <li key={message}>{message}</li>)}</ul>
      )}
      {error && <p className="form-error" role="alert">{error}</p>}
    </div>
  )
}

// The photos already saved on the post. The API replaces photos as a whole, so they are read-only here.
function CurrentPhotos({ photos, onReplace }) {
  const { t } = useTranslation()
  return (
    <div className="field">
      <div className="photos-head">
        <span>{t('postForm.current', { count: photos.length })}</span>
        <Button variant="soft" onClick={onReplace}><RefreshCw size={16} aria-hidden="true" />{t('postForm.replaceAll')}</Button>
      </div>
      <ul className="photo-grid">
        {photos.map((photo, index) => {
          const url = photoUrl(photo)
          const name = t('postForm.photoNumber', { number: index + 1 })
          return (
            <li className="photo-tile" key={photo.id}>
              {url ? <img src={url} alt={name} /> : <span className="tile-placeholder"><ImageIcon size={26} aria-hidden="true" />{name}</span>}
              {index === 0 && <span className="cover-tag">{t('postForm.cover')}</span>}
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function PostFormBody({ post }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const editing = Boolean(post)
  const [title, setTitle] = useState(post?.title ?? '')
  const [description, setDescription] = useState(post?.description ?? '')
  const [replacing, setReplacing] = useState(!editing) // a new post always uploads photos
  const [photos, setPhotos] = useState([]) // new files: { id, name, url, file }
  const [rejectedFiles, setRejectedFiles] = useState([])
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const clearError = (field) => setErrors((current) => ({ ...current, [field]: undefined }))

  // Free the preview URLs of new files when the screen closes.
  const photosRef = useRef(photos)
  useEffect(() => { photosRef.current = photos }, [photos])
  useEffect(() => () => photosRef.current.forEach((photo) => URL.revokeObjectURL(photo.url)), [])

  function addFiles(files) {
    const problems = []
    const accepted = []
    files.forEach((file) => {
      if (!ALLOWED_TYPES.includes(file.type)) problems.push(t('postForm.errors.fileType', { name: file.name }))
      else if (file.size > MAX_SIZE_MB * 1024 * 1024) problems.push(t('postForm.errors.fileSize', { name: file.name, mb: MAX_SIZE_MB }))
      else accepted.push({ id: newPhotoKey(), name: file.name, url: URL.createObjectURL(file), file })
    })
    setRejectedFiles(problems)
    setPhotos((current) => [...current, ...accepted])
    if (photos.length + accepted.length >= MIN_PHOTOS) clearError('photos')
  }

  function removePhoto(photoId) {
    setPhotos((current) => {
      const removed = current.find((photo) => photo.id === photoId)
      if (removed) URL.revokeObjectURL(removed.url)
      return current.filter((photo) => photo.id !== photoId)
    })
  }

  function keepCurrentPhotos() {
    photos.forEach((photo) => URL.revokeObjectURL(photo.url))
    setPhotos([])
    setRejectedFiles([])
    clearError('photos')
    setReplacing(false)
  }

  async function submit(event) {
    event.preventDefault()
    const found = validatePost({ title, description, photos, needsPhotos: replacing }, t)
    setErrors(found)
    setFormError('')
    if (Object.keys(found).length) return
    setSubmitting(true)
    const files = replacing ? photos.map((photo) => photo.file) : undefined
    try {
      if (editing) await updatePost({ postId: post.id, title, description, photos: files })
      else await createPost({ title, description, photos: files })
      navigate('/worker/profile', { state: { notice: editing ? 'profile.notices.changesSent' : 'profile.notices.postSent' } })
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

  return (
    <form className="worker-form" onSubmit={submit} noValidate>
      {editing && post.moderation_status === 'rejected' && (
        <div className="rejection-banner" role="note">
          <AlertCircle size={20} aria-hidden="true" />
          <div>
            <b>{t('postForm.rejectedTitle')}</b>
            {post.rejection_reason && <p dir="auto">{post.rejection_reason}</p>}
            <p>{t('postForm.rejectedHelp')}</p>
          </div>
        </div>
      )}
      <FormAlert>{formError}</FormAlert>

      <section className="card form-card">
        {editing && <div className="current-status">{t('postForm.currentStatus')} <StatusBadge status={post.moderation_status} /></div>}

        <div className={`field ${errors.title ? 'invalid' : ''}`}>
          <label htmlFor="title">{t('postForm.title')} <span className="required">*</span></label>
          <input id="title" dir="auto" maxLength={TITLE_MAX} placeholder={t('postForm.titlePlaceholder')} value={title} onChange={(event) => { setTitle(event.target.value); clearError('title') }} aria-invalid={Boolean(errors.title)} />
          {errors.title && <p className="form-error">{errors.title}</p>}
        </div>

        <div className={`field ${errors.description ? 'invalid' : ''}`}>
          <label htmlFor="description">{t('postForm.description')} <span className="required">*</span></label>
          <textarea id="description" dir="auto" rows="5" maxLength={DESCRIPTION_MAX} placeholder={t('postForm.descriptionPlaceholder')} value={description} onChange={(event) => { setDescription(event.target.value); clearError('description') }} aria-invalid={Boolean(errors.description)} />
          {errors.description && <p className="form-error">{errors.description}</p>}
        </div>

        {replacing ? (
          <>
            <PhotoUploader label={editing ? t('postForm.newPhotos') : t('postForm.photos')} photos={photos} onAdd={addFiles} onRemove={removePhoto} rejected={rejectedFiles} error={errors.photos} />
            {editing && (
              <div className="replace-note">
                <p className="field-hint">{t('postForm.replaceNote', { count: post.photos.length })}</p>
                <Button variant="outline" onClick={keepCurrentPhotos}>{t('postForm.keep')}</Button>
              </div>
            )}
          </>
        ) : (
          <CurrentPhotos photos={post.photos} onReplace={() => setReplacing(true)} />
        )}
      </section>

      <p className="note">
        <Info size={18} aria-hidden="true" />
        {editing ? t('postForm.editNote') : t('postForm.newNote')}
      </p>
      <div className="form-footer">
        <Button variant="outline" to="/worker/profile">{t('common.cancel')}</Button>
        <Button type="submit" disabled={submitting}>{submitting ? t('common.sending') : editing ? t('postForm.resubmit') : t('postForm.submit')}</Button>
      </div>
    </form>
  )
}

export default function PostForm({ mode }) {
  const { t } = useTranslation()
  const { id } = useParams()
  const editing = mode === 'edit'
  // A new post needs a worker profile; an edit needs the post (there is no single-post endpoint).
  const loader = useCallback(
    () => (editing
      ? listMyPosts().then((posts) => ({ post: posts.find((post) => post.id === Number(id)) ?? null }))
      : getMyProfile().then((profile) => ({ hasProfile: Boolean(profile) }))),
    [editing, id],
  )
  const { status, data, error, retry } = useLoad(loader)

  let content = null
  if (status === 'loading') content = <LoadingState />
  else if (status === 'error') content = <ErrorState error={error} onRetry={retry} />
  else if (!editing && !data.hasProfile) {
    content = (
      <EmptyState
        icon={UserRound}
        title={t('postForm.noProfileTitle')}
        text={t('postForm.noProfileText')}
        action={<Button to="/worker/profile/create">{t('profile.createButton')}</Button>}
      />
    )
  } else if (editing && !data.post) {
    content = <EmptyState icon={FileQuestion} title={t('postForm.notFoundTitle')} text={t('postForm.notFoundText')} action={<Button to="/worker/profile">{t('profileForm.back')}</Button>} />
  } else {
    content = <PostFormBody key={data.post?.id ?? 'new'} post={data.post} />
  }

  return (
    <Page title={editing ? t('postForm.editTitle') : t('postForm.addTitle')} subtitle={t('postForm.subtitle')} back={{ to: '/worker/profile', label: t('profileForm.back') }}>
      {content}
    </Page>
  )
}
