/**
 * Shared TypeScript contracts mirroring Aegis Crowd Safety Phase 3 backend schemas.
 */

export type Role =
  | 'admin'
  | 'supervisor'
  | 'security'
  | 'medical'
  | 'volunteer'
  | 'COMMANDER'
  | 'OPERATOR'
  | 'RESPONDER'
  | 'VIEWER';

export type SourceType = 'USB' | 'PHONE' | 'RTSP' | 'SIMULATED';

export type IncidentStatus =
  | 'Created'
  | 'Notified'
  | 'Acknowledged'
  | 'Assigned'
  | 'Resolved';

export type ZoneType =
  | 'general'
  | 'entry'
  | 'exit'
  | 'restricted'
  | 'danger'
  | 'water_edge'
  | 'medical';

export type AlertLevel = 'normal' | 'warning' | 'critical';

export type CameraStatus = 'connected' | 'disconnected' | 'error' | 'reconnecting';

export type IncidentSeverity = 'warning' | 'critical';

export type ResponderStatus = 'available' | 'assigned' | 'offline';

export type WsConnectionStatus =
  | 'connecting'
  | 'connected'
  | 'reconnecting'
  | 'disconnected';

export interface LoginRequest {
  username: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface UserClaims {
  sub: string;
  username: string;
  role: Role;
  iat: number;
  exp: number;
}

export interface TelemetryCountEvent {
  zone_id: string;
  camera_id: string;
  ts: string;
  person_count: number;
  uncertainty_low: number;
  uncertainty_high: number;
  density_p_m2: number;
  correction_source?: string | null;
  is_simulated: boolean;
}

export interface ResponderLocationUpdate {
  responder_id: string;
  lat: number | null;
  lon: number | null;
  gps_consent: boolean;
  location_updated_at: string;
}

export interface Zone {
  zone_id: string;
  name: string;
  zone_type: ZoneType;
  capacity: number;
  area_sqm: number;
  polygon: [number, number][];
  current_occupancy: number;
  density_p_m2: number;
  alert_level: AlertLevel;
  is_simulated: boolean;
  updated_at?: string | null;
}

export interface Camera {
  camera_id: string;
  name: string;
  source_type: SourceType;
  zone_id: string;
  status: CameraStatus;
  fps: number;
  is_simulated: boolean;
  lat?: number | null;
  lon?: number | null;
  source_uri?: string | null;
  last_frame_at?: string | null;
  last_error?: string | null;
  person_count?: number;
}

export interface CameraRegisterRequest {
  camera_id?: string;
  name: string;
  source_type: SourceType;
  zone_id: string;
  source_uri?: string;
  lat?: number;
  lon?: number;
  is_simulated?: boolean;
}

export interface Incident {
  incident_id: string;
  zone_id: string;
  zone_name?: string;
  title: string;
  severity: IncidentSeverity;
  status: IncidentStatus;
  description?: string | null;
  assigned_responder_id?: string | null;
  acknowledged_by?: string | null;
  is_simulated: boolean;
  created_at: string;
  updated_at: string;
  lat?: number | null;
  lon?: number | null;
}

export interface Responder {
  responder_id: string;
  name: string;
  role: Role;
  status: ResponderStatus;
  lat?: number | null;
  lon?: number | null;
  gps_consent: boolean;
  location_updated_at?: string | null;
  is_stale?: boolean;
  assigned_incident_id?: string | null;
}

export interface AnalyticsPoint {
  ts: string;
  total_occupancy: number;
  avg_density_p_m2: number;
  max_density_p_m2: number;
  active_alerts: number;
  is_simulated?: boolean;
}

export interface ZoneCapacityBreakdown {
  zone_id: string;
  name: string;
  occupancy: number;
  capacity: number;
  density_p_m2: number;
  alert_level: AlertLevel;
  is_simulated: boolean;
}

export interface AnalyticsSummary {
  total_occupancy: number;
  total_capacity: number;
  avg_density_p_m2: number;
  peak_occupancy: number;
  active_warnings: number;
  active_criticals: number;
  timeseries: AnalyticsPoint[];
  zone_breakdown: ZoneCapacityBreakdown[];
}

export interface DashboardSnapshot {
  zones: Zone[];
  cameras: Camera[];
  incidents: Incident[];
  responders: Responder[];
  analytics?: AnalyticsSummary | null;
}

export type WsEvent =
  | { type: 'snapshot'; payload: DashboardSnapshot }
  | { type: 'telemetry_update'; payload: TelemetryCountEvent }
  | { type: 'zone_update'; payload: Zone }
  | { type: 'camera_update'; payload: Camera }
  | { type: 'camera_removed'; payload: { camera_id: string } }
  | { type: 'incident_update'; payload: Incident }
  | { type: 'responder_update'; payload: Responder }
  | { type: 'heartbeat'; payload: { ts: string } };
