import { useEffect, useRef } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { MapPin } from 'lucide-react';
import type { AlertLevel, Camera, Incident, Responder, Zone } from '../contracts/types';

export interface VenueMapProps {
  zones: Zone[];
  cameras: Camera[];
  responders: Responder[];
  incidents: Incident[];
}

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
  // Backend/GeoJSON stores [lon, lat]; Leaflet L.polygon expects [lat, lon].
  return ring.map(([a, b]) => (Math.abs(a) > 45 && Math.abs(b) <= 45 ? [b, a] : [a, b]));
}

export function VenueMap({ zones, cameras, responders, incidents }: VenueMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);
  const hasFittedRef = useRef(false);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [12.9712, 77.5942],
      zoom: 16,
      zoomControl: true,
    });

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 20,
    }).addTo(map);

    const group = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerGroupRef.current = group;

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
      hasFittedRef.current = false;
    };
  }, []);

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
      const poly = L.polygon(toLeafletPolygon(zone.polygon), {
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

      poly.bindPopup(
        `<div style="font-family: Inter, sans-serif; font-size: 12px;">
          <strong>${escapeHtml(zone.name)}</strong> ${
            zone.is_simulated ? '<span style="color:#A855F7;">[SIMULATED]</span>' : ''
          }<br/>
          Type: ${escapeHtml(zone.zone_type)}<br/>
          Occupancy: <b>${zone.current_occupancy}</b> / ${zone.capacity} (${pct}%)<br/>
          Density: <b>${zone.density_p_m2.toFixed(2)} p/m²</b><br/>
          Alert: <b style="text-transform:uppercase;color:${color}">${escapeHtml(zone.alert_level)}</b>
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
        radius: 6,
        color: '#0B1117',
        weight: 1.5,
        fillColor: fill,
        fillOpacity: 0.95,
      });
      marker.bindPopup(
        `<div style="font-family: Inter, sans-serif; font-size: 12px;">
          <strong>Camera: ${escapeHtml(cam.name)}</strong><br/>
          Source: ${escapeHtml(cam.source_type)} (${isSim ? 'SIMULATED' : 'REAL'})<br/>
          Status: ${escapeHtml(cam.status)} · ${cam.fps.toFixed(1)} FPS<br/>
          Count: ${cam.person_count ?? 0}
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
        `<div style="font-family: Inter, sans-serif; font-size: 12px;">
          <strong>Responder: ${escapeHtml(resp.name)}</strong><br/>
          Role: ${escapeHtml(resp.role)} · Status: ${escapeHtml(resp.status)}<br/>
          GPS Freshness: ${stale ? '<span style="color:#F59E0B;">STALE</span>' : '<span style="color:#10B981;">FRESH</span>'}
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
        `<div style="font-family: Inter, sans-serif; font-size: 12px;">
          <strong>Incident: ${escapeHtml(inc.title)}</strong><br/>
          Severity: <b style="color:${color};text-transform:uppercase;">${escapeHtml(inc.severity)}</b><br/>
          Status: ${escapeHtml(inc.status)}
        </div>`,
      );
      pin.addTo(group);
      bounds.extend([inc.lat, inc.lon]);
    }

    if (bounds.isValid() && !hasFittedRef.current) {
      map.fitBounds(bounds, { padding: [28, 28], maxZoom: 17 });
      hasFittedRef.current = true;
    }
  }, [zones, cameras, responders, incidents]);

  const hasGeoItems =
    zones.some((z) => z.polygon && z.polygon.length >= 3) ||
    cameras.some((c) => c.lat != null && c.lon != null) ||
    responders.some((r) => r.gps_consent && r.lat != null && r.lon != null);

  return (
    <section className="aegis-panel" aria-label="Venue Map">
      <div className="aegis-panel-header">
        <h2 className="aegis-panel-title">
          <MapPin size={16} color="var(--accent-primary)" />
          <span>Venue Tactical Map</span>
        </h2>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', fontSize: 11 }}>
          <span className="badge badge-normal">Normal</span>
          <span className="badge badge-warning">Warning</span>
          <span className="badge badge-critical">Critical</span>
          <span className="badge badge-simulated">Simulated</span>
        </div>
      </div>

      <div style={{ position: 'relative', height: 400, width: '100%' }}>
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
                maxWidth: 340,
              }}
            >
              No zone polygons or geo-tagged cameras loaded yet. Register cameras or load the{' '}
              <strong>SIMULATED</strong> bathing-ghat scenario to populate tactical layers.
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
