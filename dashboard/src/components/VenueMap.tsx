import { useCallback, useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { Compass, ExternalLink, LocateFixed, Lock, MapPin, Navigation, Unlock } from 'lucide-react';
import type { AlertLevel, Camera, Incident, Responder, Zone } from '../contracts/types';

export interface VenueMapProps {
  zones: Zone[];
  cameras: Camera[];
  responders: Responder[];
  incidents: Incident[];
  onLocationResolved?: (coords: { lat: number; lon: number }) => void;
}

type MapStyleId = 'esri_street' | 'street' | 'satellite' | 'topo';

const MAP_STYLES: Record<
  MapStyleId,
  { label: string; url: string; attribution: string; maxZoom: number }
> = {
  esri_street: {
    label: '2D Clean Street',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; Esri',
    maxZoom: 19,
  },
  satellite: {
    label: '3D/Satellite View',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; Esri &mdash; Maxar, Earthstar Geographics',
    maxZoom: 19,
  },
  topo: {
    label: 'Topographic (3D Relief)',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; Esri &mdash; USGS, Intermap, Esri Japan',
    maxZoom: 19,
  },
  street: {
    label: 'OpenStreetMap',
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution: '&copy; OpenStreetMap contributors',
    maxZoom: 19,
  },
};

const ALERT_COLORS: Record<AlertLevel, string> = {
  normal: '#10B981',
  warning: '#F59E0B',
  critical: '#EF4444',
};

function escapeHtml(value: string | undefined | null): string {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function toLeafletPolygon(ring: [number, number][]): [number, number][] {
  return ring.map(([a, b]) => (Math.abs(a) > 45 && Math.abs(b) <= 45 ? [b, a] : [a, b]));
}

function navLinksHtml(lat: number, lon: number): string {
  const gmaps = `https://www.google.com/maps/dir/?api=1&destination=${lat.toFixed(6)},${lon.toFixed(6)}`;
  const apple = `https://maps.apple.com/?daddr=${lat.toFixed(6)},${lon.toFixed(6)}`;
  return `<div style="margin-top:6px;display:flex;gap:8px;flex-wrap:wrap;">
    <a href="${gmaps}" target="_blank" rel="noopener noreferrer" style="color:#0284c7;font-weight:600;text-decoration:none;">Google Maps ↗</a>
    <a href="${apple}" target="_blank" rel="noopener noreferrer" style="color:#2563eb;font-weight:600;text-decoration:none;">Apple Maps ↗</a>
  </div>`;
}

export function VenueMap({
  zones,
  cameras,
  responders,
  incidents,
  onLocationResolved,
}: VenueMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const tileLayerRef = useRef<L.TileLayer | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);
  const boundsRef = useRef<L.LatLngBounds | null>(null);
  const hasFittedRef = useRef(false);

  const [mapStyle, setMapStyle] = useState<MapStyleId>('esri_street');
  const [mapLocked, setMapLocked] = useState(true);
  const [userCoords, setUserCoords] = useState<{ lat: number; lon: number } | null>(null);
  const [locating, setLocating] = useState(false);
  const [geoError, setGeoError] = useState<string | null>(null);
  const [activeCenter, setActiveCenter] = useState<{ lat: number; lon: number }>({
    lat: 12.9712,
    lon: 77.5942,
  });

  const handleLocateMe = useCallback(
    (quiet = false) => {
      if (typeof navigator === 'undefined' || !('geolocation' in navigator)) {
        if (!quiet) setGeoError('Geolocation is not supported in this browser.');
        return;
      }
      setLocating(true);
      if (!quiet) setGeoError(null);
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const coords = { lat: pos.coords.latitude, lon: pos.coords.longitude };
          setUserCoords(coords);
          setActiveCenter(coords);
          setLocating(false);
          onLocationResolved?.(coords);
          if (mapRef.current) {
            mapRef.current.setView([coords.lat, coords.lon], 17, { animate: true });
          }
        },
        (err) => {
          setLocating(false);
          if (!quiet) {
            setGeoError(err.message || 'Location permission denied.');
          }
        },
        { enableHighAccuracy: true, timeout: 10000, maximumAge: 30000 },
      );
    },
    [onLocationResolved],
  );

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [12.9712, 77.5942],
      zoom: 16,
      zoomControl: true,
    });

    const initialStyle = MAP_STYLES.esri_street;
    const tiles = L.tileLayer(initialStyle.url, {
      attribution: initialStyle.attribution,
      maxZoom: initialStyle.maxZoom,
    }).addTo(map);

    map.on('moveend', () => {
      const c = map.getCenter();
      setActiveCenter({ lat: c.lat, lon: c.lng });
    });

    const group = L.layerGroup().addTo(map);
    mapRef.current = map;
    tileLayerRef.current = tiles;
    layerGroupRef.current = group;

    return () => {
      map.remove();
      mapRef.current = null;
      tileLayerRef.current = null;
      layerGroupRef.current = null;
      hasFittedRef.current = false;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (mapLocked) {
      map.dragging.disable();
      map.touchZoom.disable();
      map.doubleClickZoom.disable();
      map.scrollWheelZoom.disable();
      map.boxZoom.disable();
      map.keyboard.disable();
    } else {
      map.dragging.enable();
      map.touchZoom.enable();
      map.doubleClickZoom.enable();
      map.scrollWheelZoom.enable();
      map.boxZoom.enable();
      map.keyboard.enable();
    }
  }, [mapLocked]);
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (tileLayerRef.current) {
      map.removeLayer(tileLayerRef.current);
    }
    const cfg = MAP_STYLES[mapStyle];
    tileLayerRef.current = L.tileLayer(cfg.url, {
      attribution: cfg.attribution,
      maxZoom: cfg.maxZoom,
    }).addTo(map);
  }, [mapStyle]);

  useEffect(() => {
    const map = mapRef.current;
    const group = layerGroupRef.current;
    if (!map || !group) return;

    group.clearLayers();
    const bounds = L.latLngBounds([]);

    // 1. Zone Polygons
    for (const zone of zones) {
      if (!zone.polygon || zone.polygon.length < 3) continue;
      const color = ALERT_COLORS[zone.alert_level] ?? '#10B981';
      const ring = toLeafletPolygon(zone.polygon);
      const poly = L.polygon(ring, {
        color,
        weight: zone.is_simulated ? 2 : 2.5,
        dashArray: zone.is_simulated ? '6 4' : undefined,
        fillColor: color,
        fillOpacity: zone.alert_level === 'critical' ? 0.32 : 0.2,
      });

      const pct =
        zone.capacity > 0
          ? Math.round((zone.current_occupancy / zone.capacity) * 100)
          : 0;
      const center = poly.getBounds().getCenter();

      poly.bindPopup(
        `<div style="font-family: Inter, sans-serif; font-size: 12px; min-width: 190px;">
          <strong>${escapeHtml(zone.name)}</strong> ${
            zone.is_simulated ? '<span style="color:#A855F7;">[SIMULATED]</span>' : ''
          }<br/>
          Type: ${escapeHtml(zone.zone_type)}<br/>
          Occupancy: <b>${zone.current_occupancy}</b> / ${zone.capacity} (${pct}%)<br/>
          Density: <b>${zone.density_p_m2.toFixed(2)} p/m²</b><br/>
          Alert: <b style="text-transform:uppercase;color:${color}">${escapeHtml(zone.alert_level)}</b>
          ${navLinksHtml(center.lat, center.lng)}
        </div>`,
      );
      poly.addTo(group);
      bounds.extend(poly.getBounds());
    }

    // 2. Camera Markers
    for (const cam of cameras) {
      if (cam.lat == null || cam.lon == null) continue;
      const isSim = cam.is_simulated || cam.source_type === 'SIMULATED';
      const fill =
        cam.status !== 'connected' ? '#EF4444' : isSim ? '#A855F7' : '#06B6D4';

      const marker = L.circleMarker([cam.lat, cam.lon], {
        radius: 7,
        color: '#0B1117',
        weight: 2,
        fillColor: fill,
        fillOpacity: 0.95,
      });
      marker.bindPopup(
        `<div style="font-family: Inter, sans-serif; font-size: 12px; min-width: 190px;">
          <strong>Camera: ${escapeHtml(cam.name)}</strong><br/>
          Source: ${escapeHtml(cam.source_type)} (${isSim ? 'SIMULATED' : 'REAL'})<br/>
          Status: ${escapeHtml(cam.status)} · ${cam.fps.toFixed(1)} FPS<br/>
          Count: <b>${cam.person_count ?? 0}</b>
          ${navLinksHtml(cam.lat, cam.lon)}
        </div>`,
      );
      marker.addTo(group);
      bounds.extend([cam.lat, cam.lon]);
    }

    // 3. Responder Markers (consent-gated + freshness)
    for (const resp of responders) {
      if (!resp.gps_consent || resp.lat == null || resp.lon == null) continue;
      const stale = Boolean(resp.is_stale);
      const fill = stale ? '#94A3B8' : resp.status === 'assigned' ? '#38BDF8' : '#10B981';

      const marker = L.circleMarker([resp.lat, resp.lon], {
        radius: 7,
        color: '#FFFFFF',
        weight: 2,
        fillColor: fill,
        fillOpacity: stale ? 0.55 : 0.95,
      });
      marker.bindPopup(
        `<div style="font-family: Inter, sans-serif; font-size: 12px; min-width: 190px;">
          <strong>Responder: ${escapeHtml(resp.name)}</strong><br/>
          Role: ${escapeHtml(resp.role)} · Status: ${escapeHtml(resp.status)}<br/>
          GPS Freshness: ${stale ? '<span style="color:#F59E0B;">STALE</span>' : '<span style="color:#10B981;">FRESH</span>'}
          ${navLinksHtml(resp.lat, resp.lon)}
        </div>`,
      );
      marker.addTo(group);
      bounds.extend([resp.lat, resp.lon]);
    }

    // 4. Active Incident Pins
    for (const inc of incidents) {
      if (inc.status === 'Resolved') continue;
      if (inc.lat == null || inc.lon == null) continue;
      const color = inc.severity === 'critical' ? '#EF4444' : '#F59E0B';
      const pin = L.circleMarker([inc.lat, inc.lon], {
        radius: 9,
        color: '#FFFFFF',
        weight: 2,
        fillColor: color,
        fillOpacity: 0.95,
      });
      pin.bindPopup(
        `<div style="font-family: Inter, sans-serif; font-size: 12px; min-width: 190px;">
          <strong>Incident: ${escapeHtml(inc.title)}</strong><br/>
          Severity: <b style="color:${color};text-transform:uppercase;">${escapeHtml(inc.severity)}</b><br/>
          Status: ${escapeHtml(inc.status)}
          ${navLinksHtml(inc.lat, inc.lon)}
        </div>`,
      );
      pin.addTo(group);
      bounds.extend([inc.lat, inc.lon]);
    }

    // 5. Operator Real Geolocation Marker
    if (userCoords) {
      const meMarker = L.circleMarker([userCoords.lat, userCoords.lon], {
        radius: 8,
        color: '#FFFFFF',
        weight: 2.5,
        fillColor: '#2563EB',
        fillOpacity: 0.95,
      });
      meMarker.bindPopup(
        `<div style="font-family: Inter, sans-serif; font-size: 12px;">
          <strong>Your Current Location</strong><br/>
          ${userCoords.lat.toFixed(5)}, ${userCoords.lon.toFixed(5)}
          ${navLinksHtml(userCoords.lat, userCoords.lon)}
        </div>`,
      );
      meMarker.addTo(group);
      bounds.extend([userCoords.lat, userCoords.lon]);
    }

    boundsRef.current = bounds.isValid() ? bounds : null;
    if (bounds.isValid() && !hasFittedRef.current) {
      map.fitBounds(bounds, { padding: [28, 28], maxZoom: 17 });
      hasFittedRef.current = true;
    }
  }, [zones, cameras, responders, incidents, userCoords]);

  const hasGeoItems =
    Boolean(userCoords) ||
    zones.some((z) => z.polygon && z.polygon.length >= 3) ||
    cameras.some((c) => c.lat != null && c.lon != null) ||
    responders.some((r) => r.gps_consent && r.lat != null && r.lon != null);

  const gmapsCenterUrl = `https://www.google.com/maps/@?api=1&map_action=map&center=${activeCenter.lat.toFixed(6)},${activeCenter.lon.toFixed(6)}&zoom=17`;
  const appleCenterUrl = `https://maps.apple.com/?ll=${activeCenter.lat.toFixed(6)},${activeCenter.lon.toFixed(6)}&z=17`;

  return (
    <section className="aegis-panel" aria-label="Venue Map">
      <div className="aegis-panel-header" style={{ flexWrap: 'wrap', gap: 10 }}>
        <h2 className="aegis-panel-title">
          <MapPin size={16} color="var(--accent-primary)" />
          <span>Venue Tactical Map</span>
        </h2>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
          <div className="tab-bar" role="group" aria-label="Map style">
            {(Object.keys(MAP_STYLES) as MapStyleId[]).map((id) => (
              <button
                key={id}
                type="button"
                className={`tab-btn ${mapStyle === id ? 'active' : ''}`}
                onClick={() => setMapStyle(id)}
              >
                {MAP_STYLES[id].label}
              </button>
            ))}
          </div>

          <button
            type="button"
            className={`btn btn-sm ${mapLocked ? 'btn-danger' : 'btn-ghost'}`}
            onClick={() => setMapLocked((v) => !v)}
            title={mapLocked ? 'Map locked (pan/zoom disabled). Click to unlock.' : 'Lock map viewport (prevents accidental zoom/pan).'}
          >
            {mapLocked ? <Lock size={13} /> : <Unlock size={13} />}
            <span>{mapLocked ? 'Map Locked' : 'Lock Map'}</span>
          </button>

          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => handleLocateMe(false)}
            disabled={locating}
            title="Center map on your real GPS coordinates"
          >
            <LocateFixed size={13} />
            <span>{locating ? 'Locating…' : 'My Location'}</span>
          </button>

          {boundsRef.current && (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => {
                if (mapRef.current && boundsRef.current) {
                  mapRef.current.fitBounds(boundsRef.current, { padding: [28, 28], maxZoom: 17 });
                }
              }}
              title="Fit all venue markers"
            >
              <Compass size={13} />
              <span>Fit Venue</span>
            </button>
          )}

          <a
            href={gmapsCenterUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="btn btn-ghost btn-sm"
            style={{ textDecoration: 'none' }}
          >
            <Navigation size={13} />
            <span>Google Maps</span>
            <ExternalLink size={11} />
          </a>

          <a
            href={appleCenterUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="btn btn-ghost btn-sm"
            style={{ textDecoration: 'none' }}
          >
            <Navigation size={13} />
            <span>Apple Maps</span>
            <ExternalLink size={11} />
          </a>

          <div style={{ display: 'flex', gap: 6, fontSize: 11 }}>
            <span className="badge badge-normal">Normal</span>
            <span className="badge badge-warning">Warning</span>
            <span className="badge badge-critical">Critical</span>
          </div>
        </div>
      </div>

      {geoError && (
        <div
          style={{
            padding: '8px 14px',
            fontSize: 12,
            color: '#FCD34D',
            borderBottom: '1px solid var(--border-subtle)',
            background: 'rgba(245, 158, 11, 0.1)',
          }}
        >
          Geolocation: {geoError}
        </div>
      )}

      {zones.length === 0 &&
        cameras.length === 0 &&
        responders.length === 0 &&
        incidents.length === 0 &&
        !userCoords && (
          <div
            style={{
              padding: '8px 14px',
              fontSize: 12,
              color: 'var(--text-secondary)',
              borderBottom: '1px solid var(--border-subtle)',
              background: 'rgba(56, 189, 248, 0.08)',
            }}
          >
            No venue coordinates configured. Create a zone in <strong>Zones &amp; Capacity</strong> or click <strong>My Location</strong> to center the map on your real GPS position.
          </div>
        )}

      <div style={{ position: 'relative', height: 420, width: '100%' }}>
        <div ref={containerRef} style={{ height: '100%', width: '100%' }} />
        {!hasGeoItems && (
          <div
            style={{
              position: 'absolute',
              inset: 16,
              pointerEvents: 'none',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <div
              style={{
                backgroundColor: 'rgba(11, 17, 23, 0.88)',
                border: '1px solid var(--border-strong)',
                borderRadius: 'var(--radius-md)',
                padding: '14px 18px',
                textAlign: 'center',
                fontSize: 12,
                color: 'var(--text-secondary)',
                maxWidth: 360,
              }}
            >
              Click <strong>My Location</strong> to center on your real GPS coordinates, or
              register geo-tagged cameras / zones to populate tactical layers.
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
