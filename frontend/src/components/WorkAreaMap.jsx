import { useEffect } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import iconRetinaUrl from 'leaflet/dist/images/marker-icon-2x.png'
import iconUrl from 'leaflet/dist/images/marker-icon.png'
import shadowUrl from 'leaflet/dist/images/marker-shadow.png'
import { Circle, MapContainer, Marker, TileLayer, useMap, useMapEvents } from 'react-leaflet'

const pinIcon = L.icon({ iconUrl, iconRetinaUrl, shadowUrl, iconSize: [25, 41], iconAnchor: [12, 41] })
const ALGERIA = { center: [28.0, 2.6], zoom: 5 } // the whole country, until the worker sets a base

function PickOnClick({ onChange }) {
  useMapEvents({ click: (event) => onChange(event.latlng) })
  return null
}

// Keeps the whole search circle in view when the base or the radius changes.
function FitArea({ lat, lng, radiusKm }) {
  const map = useMap()
  useEffect(() => {
    if (lat === undefined) return
    map.fitBounds(L.latLng(lat, lng).toBounds(radiusKm * 2000), { animate: true, maxZoom: 15 })
  }, [map, lat, lng, radiusKm])
  return null
}

// The worker's work area (D2.1): tap the map or drag the pin to set the base location; the circle is
// the search radius. Only the worker sees this; clients never see the exact base location.
export default function WorkAreaMap({ position, radiusKm, onChange, label }) {
  return (
    <div className="location-map work-area-map" dir="ltr" aria-label={label}>
      <MapContainer center={position ?? ALGERIA.center} zoom={position ? 11 : ALGERIA.zoom} scrollWheelZoom>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <PickOnClick onChange={onChange} />
        {position && (
          <>
            <Circle center={position} radius={radiusKm * 1000} pathOptions={{ color: '#0866e8', fillOpacity: 0.12, weight: 2 }} />
            <Marker position={position} icon={pinIcon} draggable eventHandlers={{ dragend: (event) => onChange(event.target.getLatLng()) }} />
          </>
        )}
        <FitArea lat={position?.[0]} lng={position?.[1]} radiusKm={radiusKm} />
      </MapContainer>
    </div>
  )
}
