import type {
  AnalyticsSummary,
  Camera,
  CameraRegisterRequest,
  Incident,
  LoginRequest,
  Responder,
  TelemetryCountEvent,
  TokenResponse,
  UserClaims,
  Zone,
} from '../contracts/types';

const metaEnv = (import.meta as ImportMeta & { env?: Record<string, unknown> }).env;

export const API_BASE_URL: string =
  (typeof metaEnv?.VITE_API_BASE_URL === 'string' && metaEnv.VITE_API_BASE_URL.replace(/\/+$/, '')) ||
  (metaEnv?.DEV ? 'http://localhost:8000' : '');

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(`API ${status}: ${detail}`);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

export interface CalibrationPoint {
  image_x: number;
  image_y: number;
  ground_x_m: number;
  ground_y_m: number;
}

export interface CameraCalibrationResponse {
  camera_id: string;
  homography_matrix?: number[][];
  reprojection_error_m?: number;
  points_count?: number;
  calibrated_at?: string;
}

export class AegisApiClient {
  private token: string | null;
  private readonly baseUrl: string;

  constructor(token: string | null = null, baseUrl: string = API_BASE_URL) {
    this.token = token;
    this.baseUrl = baseUrl;
  }

  setToken(token: string | null): void {
    this.token = token;
  }

  getToken(): string | null {
    return this.token;
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    if (!headers.has('Content-Type') && init.body) {
      headers.set('Content-Type', 'application/json');
    }
    if (this.token && !headers.has('Authorization')) {
      headers.set('Authorization', `Bearer ${this.token}`);
    }

    const response = await fetch(`${this.baseUrl}${path}`, {
      ...init,
      headers,
    });

    if (!response.ok) {
      let detail = response.statusText || 'Request failed';
      try {
        const body = (await response.json()) as { detail?: string };
        if (body && typeof body.detail === 'string') {
          detail = body.detail;
        }
      } catch {
        // Keep statusText if response is not JSON
      }
      throw new ApiError(response.status, detail);
    }

    if (response.status === 204) {
      return undefined as T;
    }

    return (await response.json()) as T;
  }

  // Auth
  async login(payload: LoginRequest): Promise<TokenResponse> {
    const res = await this.request<TokenResponse>('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    this.token = res.access_token;
    return res;
  }

  async getMe(): Promise<UserClaims> {
    return this.request<UserClaims>('/api/v1/auth/me');
  }

  // Zones
  async listZones(): Promise<Zone[]> {
    const res = await this.request<Record<string, unknown>[] | { zones: Record<string, unknown>[] }>('/api/v1/zones');
    const rawList = Array.isArray(res) ? res : res.zones ?? [];
    return rawList.map((z) => ({
      ...(z as unknown as Zone),
      zone_id: String(z.zone_id ?? z.id ?? ''),
      area_sqm: Number(z.area_sqm ?? z.area_m2 ?? 0),
      current_occupancy: Number(z.current_occupancy ?? z.current_count ?? 0),
      density_p_m2: Number(z.density_p_m2 ?? 0),
      capacity: Number(z.capacity ?? 0),
      alert_level: (z.alert_level as Zone['alert_level']) ?? 'normal',
      polygon: (z.polygon ?? z.polygon_geojson) as Zone['polygon'],
    }));
  }

  async seedGhatScenario(): Promise<{
    status?: string;
    zones?: Zone[];
    cameras?: Camera[];
    responders?: Responder[];
    incidents?: Incident[];
  }> {
    return this.request('/api/v1/zones/seed-ghat', { method: 'POST' });
  }

  async createZone(payload: {
    code: string;
    name: string;
    zone_type: string;
    capacity: number;
    area_m2: number;
    polygon?: [number, number][];
    is_simulated?: boolean;
  }): Promise<Zone> {
    return this.request<Zone>('/api/v1/zones', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async updateZone(
    zoneId: string,
    payload: {
      name?: string;
      zone_type?: string;
      capacity?: number;
      area_m2?: number;
      polygon?: [number, number][];
    },
  ): Promise<Zone> {
    return this.request<Zone>(`/api/v1/zones/${encodeURIComponent(zoneId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
  }

  private normalizeCamera(c: Record<string, unknown>): Camera {
    const hs = String(c.health_status ?? '').toUpperCase();
    const mappedStatus: Camera['status'] =
      (c.status as Camera['status']) ??
      (hs === 'OK' || hs === 'HEALTHY'
        ? 'connected'
        : hs === 'RECONNECTING' || hs === 'DEGRADED'
          ? 'reconnecting'
          : 'disconnected');
    return {
      ...(c as unknown as Camera),
      camera_id: String(c.camera_id ?? c.id ?? ''),
      status: mappedStatus,
      fps: Number(c.fps ?? 0),
      person_count: Number(c.person_count ?? 0),
    };
  }

  // Cameras
  async listCameras(): Promise<Camera[]> {
    const res = await this.request<Record<string, unknown>[] | { cameras: Record<string, unknown>[] }>('/api/v1/cameras');
    const rawList = Array.isArray(res) ? res : res.cameras ?? [];
    return rawList.map((c) => this.normalizeCamera(c));
  }

  async registerCamera(payload: CameraRegisterRequest & { code?: string; lat?: number; lon?: number }): Promise<Camera> {
    const body = {
      zone_id: payload.zone_id,
      code: payload.code || `CAM-${Date.now().toString(36).toUpperCase()}`,
      name: payload.name,
      lat: payload.lat ?? 12.9712,
      lon: payload.lon ?? 77.5942,
      source_type: payload.source_type,
      source_uri: payload.source_uri || (payload.source_type === 'USB' ? 'usb://0' : `${payload.source_type.toLowerCase()}://live`),
      is_simulated: payload.is_simulated ?? payload.source_type === 'SIMULATED',
    };
    const created = await this.request<Record<string, unknown>>('/api/v1/cameras', {
      method: 'POST',
      body: JSON.stringify(body),
    });
    return this.normalizeCamera(created);
  }

  async testWebcam(deviceIndex: number): Promise<{
    available: boolean;
    device_index: number;
    width?: number | null;
    height?: number | null;
    deployment_mode: string;
    message: string;
  }> {
    return this.request('/api/v1/cameras/test-webcam', {
      method: 'POST',
      body: JSON.stringify({ device_index: deviceIndex }),
    });
  }

  async createPairingQr(payload?: {
    camera_id?: string;
    lan_ip?: string;
    port?: number;
  }): Promise<{
    camera_id: string;
    token: string;
    expires_in_seconds: number;
    pairing_url: string;
  }> {
    return this.request('/api/v1/cameras/pair-qr', {
      method: 'POST',
      body: payload ? JSON.stringify(payload) : undefined,
    });
  }

  async redeemPairingToken(token: string): Promise<{
    camera_id: string;
    upload_endpoint: string;
    camera_token: string;
    token_type: string;
    expires_in_seconds: number;
  }> {
    return this.request(`/api/v1/cameras/pair/${encodeURIComponent(token)}/redeem`, {
      method: 'POST',
    });
  }

  async createWebcamSession(cameraId: string): Promise<{
    camera_id: string;
    upload_endpoint: string;
    camera_token: string;
    token_type: string;
    expires_in_seconds: number;
  }> {
    return this.request(`/api/v1/cameras/${encodeURIComponent(cameraId)}/webcam-session`, {
      method: 'POST',
    });
  }

  getLiveFrameUrl(cameraId: string, bust?: number): string {
    const tokenParam = this.token ? `token=${encodeURIComponent(this.token)}` : '';
    const bustParam = bust !== undefined ? `t=${bust}` : '';
    const qs = [tokenParam, bustParam].filter(Boolean).join('&');
    return `${this.baseUrl}/api/v1/cameras/${encodeURIComponent(cameraId)}/live.jpg${qs ? `?${qs}` : ''}`;
  }

  async uploadPhoneFrame(
    cameraId: string,
    cameraToken: string,
    frameB64: string,
    gps?: { gps_consent: boolean; lat?: number; lon?: number },
  ): Promise<{
    status: string;
    camera_id: string;
    width: number;
    height: number;
    person_count: number;
    lat: number | null;
    lon: number | null;
    gps_consent: boolean;
    gps_scope_note: string;
    persisted: boolean;
  }> {
    return this.request(`/api/v1/cameras/${encodeURIComponent(cameraId)}/phone-frame`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${cameraToken}`,
      },
      body: JSON.stringify({
        frame_b64: frameB64,
        gps_consent: Boolean(gps?.gps_consent),
        lat: gps?.lat,
        lon: gps?.lon,
      }),
    });
  }

  async removeCamera(cameraId: string): Promise<void> {
    await this.request<void>(`/api/v1/cameras/${encodeURIComponent(cameraId)}`, {
      method: 'DELETE',
    });
  }

  async reconnectCamera(cameraId: string): Promise<Camera> {
    return this.request<Camera>(
      `/api/v1/cameras/${encodeURIComponent(cameraId)}/reconnect`,
      { method: 'POST' },
    );
  }

  async calibrateCamera(
    cameraId: string,
    points: CalibrationPoint[],
  ): Promise<CameraCalibrationResponse> {
    return this.request<CameraCalibrationResponse>(
      `/api/v1/cameras/${encodeURIComponent(cameraId)}/calibrate`,
      {
        method: 'POST',
        body: JSON.stringify({ points }),
      },
    );
  }

  // Incidents (FSM transitions)
  async listIncidents(): Promise<Incident[]> {
    const res = await this.request<Incident[] | { incidents: Incident[] }>(
      '/api/v1/incidents',
    );
    return Array.isArray(res) ? res : res.incidents;
  }

  async acknowledgeIncident(incidentId: string): Promise<Incident> {
    return this.request<Incident>(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/acknowledge`,
      { method: 'POST' },
    );
  }

  async assignIncident(incidentId: string, responderId: string): Promise<Incident> {
    return this.request<Incident>(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/assign`,
      {
        method: 'POST',
        body: JSON.stringify({ responder_id: responderId }),
      },
    );
  }

  async resolveIncident(incidentId: string): Promise<Incident> {
    return this.request<Incident>(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/resolve`,
      { method: 'POST' },
    );
  }

  // Responders
  async listResponders(): Promise<Responder[]> {
    const res = await this.request<Responder[] | { responders: Responder[] }>(
      '/api/v1/responders',
    );
    return Array.isArray(res) ? res : res.responders;
  }

  // Telemetry & Analytics
  async getLatestTelemetry(): Promise<{
    zones: Record<string, TelemetryCountEvent>;
    count: number;
  }> {
    return this.request('/api/v1/telemetry/latest');
  }

  async getAnalyticsSummary(): Promise<AnalyticsSummary> {
    return this.request<AnalyticsSummary>('/api/v1/analytics/summary');
  }

  async getSyncStatus(): Promise<{
    deployment_mode: 'local' | 'cloud' | 'hybrid';
    edges: Array<{ edge_id: string; last_seq: number; last_sync_at: string | null; acked_count: number }>;
    total_acked_events: number;
  }> {
    return this.request('/api/v1/sync/status');
  }
}

export const apiClient = new AegisApiClient();
