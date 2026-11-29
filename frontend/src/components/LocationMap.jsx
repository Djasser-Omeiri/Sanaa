import { useEffect } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import iconRetinaUrl from 'leaflet/dist/images/marker-icon-2x.png'
import iconUrl from 'leaflet/dist/images/marker-icon.png'
import shadowUrl from 'leaflet/dist/images/marker-shadow.png'
import { MapContainer, Marker, TileLayer, useMap, useMapEvents } from 'react-leaflet'

// Leaflet's default pin images are not found by Vite, so the pin is declared here.
const pinIcon = L.icon({ iconUrl, iconRetinaUrl, shadowUrl, iconSize: [25, 41], iconAnchor: [12, 41] })

const ALGIERS = { lat: 36.7538, lng: 3.0588 }

function MoveOnClick({ onChange }) {
  useMapEvents({ click: (event) => onChange(event.latlng) })
  return null
}

// Centres the map when `focus` changes (after "Use my location"), not on every pin move.
function FlyTo({ focus }) {
  const map = useMap()
  useEffect(() => {
    if (focus) map.setView(focus, 16, { animate: false }) // no animation: the map may close right after
  }, [map, focus])
  return null
}

// A real map (OpenStreetMap). Click it or drag the pin to choose the exact location.
export default function LocationMap({ position, focus, onChange, label }) {
  return (
    <div className="location-map" dir="ltr" aria-label={label}>
      <MapContainer center={position ?? ALGIERS} zoom={position ? 15 : 12} scrollWheelZoom>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <MoveOnClick onChange={onChange} />
        <FlyTo focus={focus} />
        {position && (
          <Marker
            position={position}
            icon={pinIcon}
            draggable
            eventHandlers={{ dragend: (event) => onChange(event.target.getLatLng()) }}
          />
        )}
      </MapContainer>
    </div>
  )
}
