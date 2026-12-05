import { useEffect } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import iconRetinaUrl from 'leaflet/dist/images/marker-icon-2x.png'
import iconUrl from 'leaflet/dist/images/marker-icon.png'
import shadowUrl from 'leaflet/dist/images/marker-shadow.png'
import { Circle, MapContainer, Marker, TileLayer, useMap } from 'react-leaflet'

const pinIcon = L.icon({ iconUrl, iconRetinaUrl, shadowUrl, iconSize: [25, 41], iconAnchor: [12, 41] })

// Zooms so the whole circle is visible, again whenever the radius changes.
function FitCircle({ center, radiusKm }) {
  const map = useMap()
  useEffect(() => {
    map.fitBounds(L.latLng(center).toBounds(radiusKm * 2000), { animate: false })
  }, [map, center, radiusKm])
  return null
}

// A read-only map: a pin at `center`, with a circle of `radiusKm` around it when a radius is given.
// - Worker's nearby requests (D2.2): the worker's search area. Requests themselves are never
//   placed on a map for workers, because they only see the general area (FC2).
// - Client's own request (E2.2): just the pin at the exact location, which only the owner sees.
export default function AreaMap({ center, radiusKm, label }) {
  return (
    <div className="location-map area-map" dir="ltr" role="img" aria-label={label}>
      <MapContainer center={center} zoom={radiusKm ? 11 : 15} scrollWheelZoom={false}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {radiusKm && <Circle center={center} radius={radiusKm * 1000} pathOptions={{ color: '#0866e8', fillOpacity: 0.12, weight: 2 }} />}
        <Marker position={center} icon={pinIcon} />
        {radiusKm && <FitCircle center={center} radiusKm={radiusKm} />}
      </MapContainer>
    </div>
  )
}
