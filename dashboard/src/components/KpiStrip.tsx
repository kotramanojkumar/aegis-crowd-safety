import {
  AlertTriangle,
  Camera as CameraIcon,
  ShieldAlert,
  UserCheck,
  Users,
} from 'lucide-react';
import type { Camera, Incident, Responder, Zone } from '../contracts/types';

export interface KpiStripProps {
  cameras: Camera[];
  zones: Zone[];
  incidents: Incident[];
  responders: Responder[];
}

export function KpiStrip({ cameras, zones, incidents, responders }: KpiStripProps) {
  const connectedCameras = cameras.filter((c) => c.status === 'connected').length;
  const disconnectedCameras = cameras.length - connectedCameras;

  const totalOccupancy = zones.reduce((acc, z) => acc + z.current_occupancy, 0);
  const totalCapacity = zones.reduce((acc, z) => acc + z.capacity, 0);
  const hasSimulatedData =
    zones.some((z) => z.is_simulated) || cameras.some((c) => c.is_simulated);
  const utilizationPct =
    totalCapacity > 0 ? Math.round((totalOccupancy / totalCapacity) * 100) : 0;

  const warningZones = zones.filter((z) => z.alert_level === 'warning').length;
  const criticalZones = zones.filter((z) => z.alert_level === 'critical').length;

  const activeIncidents = incidents.filter((i) => i.status !== 'Resolved');
  const unacknowledgedIncidents = activeIncidents.filter(
    (i) => i.status === 'Created' || i.status === 'Notified',
  ).length;

  const availableResponders = responders.filter((r) => r.status === 'available').length;
  const assignedResponders = responders.filter((r) => r.status === 'assigned').length;

  const entryOccupancy = zones
    .filter((z) => z.zone_type === 'entry')
    .reduce((acc, z) => acc + z.current_occupancy, 0);
  const exitOccupancy = zones
    .filter((z) => z.zone_type === 'exit')
    .reduce((acc, z) => acc + z.current_occupancy, 0);
  const camerasPerZone = cameras.reduce<Record<string, number>>((acc, cam) => {
    if (cam.zone_id) acc[cam.zone_id] = (acc[cam.zone_id] ?? 0) + 1;
    return acc;
  }, {});
  const dedupZones = Object.values(camerasPerZone).filter((n) => n > 1).length;

  return (
    <section className="kpi-strip" aria-label="Operational Key Performance Indicators">
      <div className="kpi-card">
        <div className="kpi-label">
          <span>Cameras</span>
          <CameraIcon size={15} color="var(--accent-primary)" />
        </div>
        <div className="kpi-value tabular-nums">
          {connectedCameras}
          <span style={{ fontSize: 14, color: 'var(--text-muted)', fontWeight: 500 }}>
            {' '}
            / {cameras.length}
          </span>
        </div>
        <div className="kpi-sub tabular-nums">
          <span style={{ color: 'var(--status-normal)' }}>{connectedCameras} connected</span>
          <span
            style={{
              color:
                disconnectedCameras > 0 ? 'var(--status-warning)' : 'var(--text-muted)',
            }}
          >
            {disconnectedCameras} offline
          </span>
        </div>
      </div>

      <div className="kpi-card">
        <div className="kpi-label">
          <span>Total Occupancy</span>
          <Users size={15} color="var(--accent-primary)" />
        </div>
        <div className="kpi-value tabular-nums" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span>{totalOccupancy.toLocaleString()}</span>
          {hasSimulatedData && <span className="badge badge-simulated">SIMULATED</span>}
        </div>
        <div className="kpi-sub tabular-nums">
          <span>
            {totalCapacity > 0
              ? `${utilizationPct}% of ${totalCapacity.toLocaleString()} cap`
              : 'No zones configured'}
          </span>
        </div>
      </div>

      <div className="kpi-card">
        <div className="kpi-label">
          <span>Zone Alerts</span>
          <AlertTriangle
            size={15}
            color={
              criticalZones > 0
                ? 'var(--status-critical)'
                : warningZones > 0
                  ? 'var(--status-warning)'
                  : 'var(--status-normal)'
            }
          />
        </div>
        <div className="kpi-value tabular-nums">
          {warningZones + criticalZones}
        </div>
        <div className="kpi-sub tabular-nums">
          <span
            style={{
              color: warningZones > 0 ? 'var(--status-warning)' : 'var(--text-muted)',
            }}
          >
            {warningZones} warning
          </span>
          <span
            style={{
              color: criticalZones > 0 ? 'var(--status-critical)' : 'var(--text-muted)',
            }}
          >
            {criticalZones} critical
          </span>
        </div>
      </div>

      <div className="kpi-card">
        <div className="kpi-label">
          <span>Active Incidents</span>
          <ShieldAlert
            size={15}
            color={
              unacknowledgedIncidents > 0
                ? 'var(--status-critical)'
                : 'var(--accent-primary)'
            }
          />
        </div>
        <div className="kpi-value tabular-nums">{activeIncidents.length}</div>
        <div className="kpi-sub tabular-nums">
          <span
            style={{
              color:
                unacknowledgedIncidents > 0
                  ? 'var(--status-critical)'
                  : 'var(--text-muted)',
            }}
          >
            {unacknowledgedIncidents} unacknowledged
          </span>
        </div>
      </div>

      <div className="kpi-card">
        <div className="kpi-label">
          <span>Responders</span>
          <UserCheck size={15} color="var(--status-normal)" />
        </div>
        <div className="kpi-value tabular-nums">{responders.length}</div>
        <div className="kpi-sub tabular-nums">
          <span style={{ color: 'var(--status-normal)' }}>
            {availableResponders} available
          </span>
          <span style={{ color: 'var(--accent-primary)' }}>
            {assignedResponders} assigned
          </span>
        </div>
      </div>

      <div className="kpi-card">
        <div className="kpi-label">
          <span>In / Out Gate Flow</span>
          <Users size={15} color="var(--accent-primary)" />
        </div>
        <div className="kpi-value tabular-nums" style={{ fontSize: 20 }}>
          {entryOccupancy} <span style={{ color: 'var(--text-muted)', fontSize: 13 }}>IN</span> /{' '}
          {exitOccupancy} <span style={{ color: 'var(--text-muted)', fontSize: 13 }}>OUT</span>
        </div>
        <div className="kpi-sub tabular-nums">
          <span style={{ color: dedupZones > 0 ? 'var(--status-normal)' : 'var(--text-muted)' }}>
            {dedupZones > 0
              ? `${dedupZones} zone(s) multi-cam dedup`
              : 'Single-cam per zone'}
          </span>
        </div>
      </div>
    </section>
  );
}
