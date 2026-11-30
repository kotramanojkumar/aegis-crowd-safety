import type {
  Incident,
  IncidentStatus,
  LoginRequest,
  ResponderLocationUpdate,
  ResponderProfile,
  TokenResponse,
  UserClaims,
} from '../contracts/types';

interface ViteImportMeta extends ImportMeta {
  readonly env?: {
    readonly DEV?: boolean;
    readonly VITE_API_BASE_URL?: string;
  };
}

const metaPwa = (import.meta as ViteImportMeta).env;
const RAW_BASE_URL =
  metaPwa?.VITE_API_BASE_URL ??
  (metaPwa?.DEV ? 'http://localhost:8000' : '');

export const API_BASE_URL = RAW_BASE_URL.replace(/\/+$/, '');

// SEC-007 remediation: never persist bearer JWTs in browser web storage.
// Authentication uses HttpOnly session cookies (`credentials: 'include'`)
// plus an optional in-memory token for the active page lifetime only.
let inMemoryToken: string | null = null;

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

export function getStoredToken(): string | null {
  return inMemoryToken;
}

export function setStoredToken(token: string): void {
  inMemoryToken = token;
}

export function clearStoredToken(): void {
  inMemoryToken = null;
}

async function parseErrorDetail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown; message?: unknown };
    if (typeof body.detail === 'string' && body.detail.length > 0) {
      return body.detail;
    }
    if (Array.isArray(body.detail) && body.detail.length > 0) {
      const first = body.detail[0] as { msg?: unknown } | undefined;
      if (first && typeof first.msg === 'string') {
        return first.msg;
      }
    }
    if (typeof body.message === 'string' && body.message.length > 0) {
      return body.message;
    }
  } catch {
    // Fallback to status text below.
  }
  return response.statusText || `HTTP ${response.status}`;
}

async function requestJson<T>(
  path: string,
  options: RequestInit & { token?: string } = {},
): Promise<T> {
  const { token, headers, ...rest } = options;
  const mergedHeaders = new Headers(headers);

  if (!mergedHeaders.has('Content-Type') && rest.body !== undefined) {
    mergedHeaders.set('Content-Type', 'application/json');
  }
  if (token) {
    mergedHeaders.set('Authorization', `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
    credentials: 'include',
    headers: mergedHeaders,
  });

  if (!response.ok) {
    const detail = await parseErrorDetail(response);
    throw new ApiError(response.status, detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export async function login(payload: LoginRequest): Promise<TokenResponse> {
  return requestJson<TokenResponse>('/api/v1/auth/login?set_cookie=true', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function getMe(token: string): Promise<UserClaims> {
  return requestJson<UserClaims>('/api/v1/auth/me', {
    method: 'GET',
    token,
  });
}

function normalizeResponder(raw: Record<string, unknown>): ResponderProfile {
  return {
    responder_id: String(raw.responder_id ?? raw.id ?? ''),
    name: String(raw.name ?? raw.full_name ?? raw.username ?? ''),
    role: raw.role as ResponderProfile['role'],
    available: Boolean(raw.available ?? raw.is_available ?? false),
    gps_consent: Boolean(raw.gps_consent ?? false),
    lat: raw.lat != null ? Number(raw.lat) : null,
    lon: raw.lon != null ? Number(raw.lon) : null,
    location_updated_at: raw.location_updated_at ? String(raw.location_updated_at) : null,
  };
}

function normalizeIncident(raw: Record<string, unknown>): Incident {
  return {
    incident_id: String(raw.incident_id ?? raw.id ?? ''),
    zone_id: String(raw.zone_id ?? ''),
    title: String(raw.title ?? ''),
    description: raw.description ? String(raw.description) : undefined,
    severity: raw.severity as Incident['severity'],
    status: raw.status as Incident['status'],
    assigned_responder_id: raw.assigned_responder_id ? String(raw.assigned_responder_id) : null,
    created_at: String(raw.created_at ?? ''),
    updated_at: String(raw.updated_at ?? ''),
  };
}

export async function listResponders(token: string): Promise<ResponderProfile[]> {
  const res = await requestJson<Record<string, unknown>[] | { responders: Record<string, unknown>[] }>('/api/v1/responders', {
    method: 'GET',
    token,
  });
  const list = Array.isArray(res) ? res : res.responders ?? [];
  return list.map(normalizeResponder);
}

export async function getResponder(
  responderId: string,
  token: string,
): Promise<ResponderProfile> {
  const res = await requestJson<Record<string, unknown>>(
    `/api/v1/responders/${encodeURIComponent(responderId)}`,
    {
      method: 'GET',
      token,
    },
  );
  return normalizeResponder(res);
}

export async function updateResponderAvailability(
  responderId: string,
  available: boolean,
  token: string,
): Promise<ResponderProfile> {
  const res = await requestJson<Record<string, unknown>>(
    `/api/v1/responders/${encodeURIComponent(responderId)}/availability`,
    {
      method: 'PATCH',
      token,
      body: JSON.stringify({ is_available: available }),
    },
  );
  return normalizeResponder(res);
}

export async function updateResponderLocation(
  responderId: string,
  payload: ResponderLocationUpdate,
  token: string,
): Promise<ResponderProfile> {
  // Enforce explicit GPS consent at the network boundary: never transmit
  // coordinates when gps_consent is false.
  const sanitizedPayload = payload.gps_consent
    ? {
        lat: payload.lat,
        lon: payload.lon,
        gps_consent: true,
        location_updated_at: payload.location_updated_at,
      }
    : {
        lat: null,
        lon: null,
        gps_consent: false,
        location_updated_at: payload.location_updated_at,
      };

  const res = await requestJson<Record<string, unknown>>(
    `/api/v1/responders/${encodeURIComponent(responderId)}/location`,
    {
      method: 'POST',
      token,
      body: JSON.stringify(sanitizedPayload),
    },
  );
  return normalizeResponder(res);
}

export async function listIncidents(
  token: string,
  statusFilter?: IncidentStatus,
): Promise<Incident[]> {
  const query = statusFilter
    ? `?status=${encodeURIComponent(statusFilter)}`
    : '';
  const res = await requestJson<Record<string, unknown>[] | { incidents: Record<string, unknown>[] }>(`/api/v1/incidents${query}`, {
    method: 'GET',
    token,
  });
  const list = Array.isArray(res) ? res : res.incidents ?? [];
  return list.map(normalizeIncident);
}

export async function acknowledgeIncident(
  incidentId: string,
  token: string,
  note?: string,
): Promise<Incident> {
  void note;
  const res = await requestJson<Record<string, unknown>>(
    `/api/v1/incidents/${encodeURIComponent(incidentId)}/acknowledge`,
    {
      method: 'POST',
      token,
    },
  );
  return normalizeIncident(res);
}

export async function resolveIncident(
  incidentId: string,
  token: string,
  note?: string,
): Promise<Incident> {
  void note;
  const res = await requestJson<Record<string, unknown>>(
    `/api/v1/incidents/${encodeURIComponent(incidentId)}/resolve`,
    {
      method: 'POST',
      token,
    },
  );
  return normalizeIncident(res);
}
