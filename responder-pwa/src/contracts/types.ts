/**
 * Shared TypeScript contracts mirroring Aegis Crowd Safety backend schemas (Phase 1–3).
 */

export type Role = 'admin' | 'supervisor' | 'security' | 'medical' | 'volunteer';

export type SourceType = 'USB' | 'PHONE' | 'RTSP' | 'SIMULATED';

export type IncidentStatus =
  | 'Created'
  | 'Notified'
  | 'Acknowledged'
  | 'Assigned'
  | 'Resolved';

export type IncidentSeverity = 'low' | 'medium' | 'high' | 'critical';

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

export interface ResponderLocationUpdate {
  responder_id: string;
  lat: number | null;
  lon: number | null;
  gps_consent: boolean;
  location_updated_at: string;
}

export interface ResponderAvailabilityUpdate {
  available: boolean;
}

export interface ResponderProfile {
  responder_id: string;
  user_id?: string | null;
  name: string;
  role: Role;
  available: boolean;
  gps_consent: boolean;
  lat: number | null;
  lon: number | null;
  location_updated_at: string | null;
  is_location_stale?: boolean;
}

export interface Incident {
  incident_id: string;
  zone_id: string;
  status: IncidentStatus;
  severity: IncidentSeverity | string;
  title?: string | null;
  description?: string | null;
  assigned_responder_id?: string | null;
  acknowledged_by?: string | null;
  resolved_by?: string | null;
  created_at: string;
  updated_at: string;
  acknowledged_at?: string | null;
  resolved_at?: string | null;
}

export interface IncidentActionRequest {
  note?: string;
}
