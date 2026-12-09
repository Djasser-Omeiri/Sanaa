import { Link } from 'react-router-dom'
import { Globe, ImagePlus, MapPin, Star } from 'lucide-react'
import logoUrl from '../assets/sanaa-logo.png'
import { useTranslation } from 'react-i18next'
import { stageOf } from '../utils/moderation.js'


// Colour of each status; the label comes from the translations (status.*).
const STATUS_TONES = {
  open: 'blue',
  worker_confirmed: 'green',
  completed: 'gray',
  applied: 'blue',
  confirmed: 'green',
  not_selected: 'gray',
  pending: 'amber',
  approved: 'green',
  rejected: 'red',
}

export function Button({ variant = 'primary', to, className = '', children, ...props }) {
  const classes = `btn btn-${variant} ${className}`
  if (to) return <Link to={to} className={classes} {...props}>{children}</Link>
  return <button type="button" className={classes} {...props}>{children}</button>
}

export function Badge({ tone = 'blue', children }) {
  return <span className={`badge badge-${tone}`}>{children}</span>
}

export function StatusBadge({ status }) {
  const { t } = useTranslation()
  return <Badge tone={STATUS_TONES[status] ?? 'gray'}>{t(`status.${status}`, { defaultValue: status })}</Badge>
}

// A client request: "Waiting for approval" / "Rejected" while staff review it, then its job status.
export function RequestBadge({ request }) {
  const { t } = useTranslation()
  const stage = stageOf(request)
  if (stage === 'pending') return <Badge tone="amber">{t('requestModeration.badge.pending')}</Badge>
  if (stage === 'rejected') return <Badge tone="red">{t('requestModeration.badge.rejected')}</Badge>
  return <StatusBadge status={request.status} />
}

export function Avatar({ initials, size = 'md' }) {
  return <span className={`avatar avatar-${size}`}>{initials}</span>
}

export function Stars({ value = 5 }) {
  return (
    <span className="stars" role="img" aria-label={`${value} out of 5`}>
      {[1, 2, 3, 4, 5].map((n) => <Star key={n} size={15} fill={n <= Math.round(value) ? 'currentColor' : 'none'} />)}
    </span>
  )
}

export function Field({ label, children }) {
  return <label className="field"><span>{label}</span>{children}</label>
}

export function Tabs({ options, value, onChange }) {
  return (
    <div className="tabs" role="tablist">
      {options.map(([key, label]) => (
        <button key={key} type="button" role="tab" aria-selected={value === key} className={value === key ? 'active' : ''} onClick={() => onChange(key)}>
          {label}
        </button>
      ))}
    </div>
  )
}

const LANGS = [['fr', 'FR'], ['ar', 'AR'], ['en', 'EN']]

// The language switch from the design: a pill with a globe and FR | AR | EN. The active language
// has a blue highlight that slides to the new choice. The order stays FR, AR, EN in Arabic too.
export function LanguagePill({ compact = false }) {
  const { i18n, t } = useTranslation()
  const current = (i18n.resolvedLanguage || i18n.language || 'fr').slice(0, 2)
  const index = Math.max(0, LANGS.findIndex(([code]) => code === current))

  return (
    <div className={`language-pill ${compact ? 'compact' : ''}`} role="radiogroup" aria-label={t('lang.label')} dir="ltr">
      <Globe size={compact ? 16 : 18} aria-hidden="true" />
      <div className="lang-options" style={{ '--lang-index': index }}>
        <span className="lang-thumb" aria-hidden="true" />
        {LANGS.map(([code, label]) => (
          <button
            key={code}
            type="button"
            role="radio"
            aria-checked={current === code}
            lang={code}
            title={t(`lang.${code}`)}
            className={current === code ? 'active' : ''}
            onClick={() => current !== code && i18n.changeLanguage(code)}
          >
            {label}
          </button>
        ))}
      </div>
    </div>
  )
}

// SANAA logo exported from Figma.
export function Logo() {
  return <img className="logo" src={logoUrl} alt="SANAA" width="480" height="160" />
}

export function PhotoSlot({ label, add = false }) {
  return <div className={`photo-slot ${add ? 'photo-add' : ''}`}><ImagePlus size={24} />{label && <span>{label}</span>}</div>
}

export function MapPreview({ label = 'Map · Algiers', tall = false, radius = false }) {
  return (
    <div className={`map ${tall ? 'map-tall' : ''}`} role="img" aria-label={label}>
      {radius && <span className="map-radius" />}
      <MapPin className="map-pin" size={32} fill="currentColor" stroke="white" />
      <span className="map-label">{label}</span>
    </div>
  )
}

// Themed range slider (distance / radius). --fill drives the blue part of the track.
export function RangeSlider({ min, max, value, onChange, ...props }) {
  const fill = max > min ? ((value - min) / (max - min)) * 100 : 0
  return (
    <input
      type="range"
      className="range-slider"
      min={min}
      max={max}
      value={value}
      style={{ '--fill': `${Math.min(100, Math.max(0, fill))}%` }}
      onChange={(event) => onChange(Number(event.target.value))}
      {...props}
    />
  )
}
