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

// A read-only map of a search area: a pin at `center` and a circle of `radiusKm` around it.
// Used for the worker's nearby requests (D2.2): requests themselves are never placed on a map,
// because workers only see their general area (FC2).
export default function AreaMap({ center, radiusKm, label }) {
  return (
    <div className="location-map area-map" dir="ltr" role="img" aria-label={label}>
      <MapContainer center={center} zoom={11} scrollWheelZoom={false}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <Circle center={center} radius={radiusKm * 1000} pathOptions={{ color: '#0866e8', fillOpacity: 0.12, weight: 2 }} />
        <Marker position={center} icon={pinIcon} />
        <FitCircle center={center} radiusKm={radiusKm} />
      </MapContainer>
    </div>
  )
}
