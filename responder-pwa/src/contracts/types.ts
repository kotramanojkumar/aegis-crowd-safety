/**
 * Shared TypeScript contracts mirroring Aegis Crowd Safety backend schemas.
 */

export type Role = 'COMMANDER' | 'OPERATOR' | 'RESPONDER' | 'VIEWER';

export type SourceType = 'USB' | 'PHONE' | 'RTSP' | 'SIMULATED';

export type IncidentStatus =
  | 'Created'
  | 'Notified'
  | 'Acknowledged'
  | 'Assigned'
  | 'Resolved';

export interface TelemetryCountEvent {
  event_id: string;
  camera_id: string;
  source_type: SourceType;
  timestamp: string;
  person_count: number;
  density_per_sqm?: number;
  confidence?: number;
  is_simulated: boolean;
}

export interface ResponderLocationUpdate {
  responder_id: string;
  latitude: number;
  longitude: number;
  accuracy_meters?: number;
  gps_consent: boolean;
  location_updated_at: string;
}
