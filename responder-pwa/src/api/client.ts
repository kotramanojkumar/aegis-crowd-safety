import type {
  Incident,
  IncidentActionRequest,
  IncidentStatus,
  LoginRequest,
  ResponderAvailabilityUpdate,
  ResponderLocationUpdate,
  ResponderProfile,
  TokenResponse,
  UserClaims,
} from '../contracts/types';

interface ViteImportMeta extends ImportMeta {
  readonly env?: {
    readonly VITE_API_BASE_URL?: string;
  };
}

const RAW_BASE_URL =
  (import.meta as ViteImportMeta).env?.VITE_API_BASE_URL ??
  'http://localhost:8000';

export const API_BASE_URL = RAW_BASE_URL.replace(/\/+$/, '');

const TOKEN_STORAGE_KEY = 'aegis_responder_jwt';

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
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string): void {
  try {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } catch {
    // Ignore storage quota or private-mode errors.
  }
}

export function clearStoredToken(): void {
  try {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // Ignore storage errors.
  }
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
  return requestJson<TokenResponse>('/api/v1/auth/login', {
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

export async function listResponders(token: string): Promise<ResponderProfile[]> {
  return requestJson<ResponderProfile[]>('/api/v1/responders', {
    method: 'GET',
    token,
  });
}

export async function getResponder(
  responderId: string,
  token: string,
): Promise<ResponderProfile> {
  return requestJson<ResponderProfile>(
    `/api/v1/responders/${encodeURIComponent(responderId)}`,
    {
      method: 'GET',
      token,
    },
  );
}

export async function updateResponderAvailability(
  responderId: string,
  available: boolean,
  token: string,
): Promise<ResponderProfile> {
  const body: ResponderAvailabilityUpdate = { available };
  return requestJson<ResponderProfile>(
    `/api/v1/responders/${encodeURIComponent(responderId)}/availability`,
    {
      method: 'PATCH',
      token,
      body: JSON.stringify(body),
    },
  );
}

export async function updateResponderLocation(
  responderId: string,
  payload: ResponderLocationUpdate,
  token: string,
): Promise<ResponderProfile> {
  // Enforce explicit GPS consent at the network boundary: never transmit
  // coordinates when gps_consent is false.
  const sanitizedPayload: ResponderLocationUpdate = payload.gps_consent
    ? {
        responder_id: responderId,
        lat: payload.lat,
        lon: payload.lon,
        gps_consent: true,
        location_updated_at: payload.location_updated_at,
      }
    : {
        responder_id: responderId,
        lat: null,
        lon: null,
        gps_consent: false,
        location_updated_at: payload.location_updated_at,
      };

  return requestJson<ResponderProfile>(
    `/api/v1/responders/${encodeURIComponent(responderId)}/location`,
    {
      method: 'POST',
      token,
      body: JSON.stringify(sanitizedPayload),
    },
  );
}

export async function listIncidents(
  token: string,
  statusFilter?: IncidentStatus,
): Promise<Incident[]> {
  const query = statusFilter
    ? `?status=${encodeURIComponent(statusFilter)}`
    : '';
  return requestJson<Incident[]>(`/api/v1/incidents${query}`, {
    method: 'GET',
    token,
  });
}

export async function acknowledgeIncident(
  incidentId: string,
  token: string,
  note?: string,
): Promise<Incident> {
  const body: IncidentActionRequest = note ? { note } : {};
  return requestJson<Incident>(
    `/api/v1/incidents/${encodeURIComponent(incidentId)}/acknowledge`,
    {
      method: 'POST',
      token,
      body: JSON.stringify(body),
    },
  );
}

export async function resolveIncident(
  incidentId: string,
  token: string,
  note?: string,
): Promise<Incident> {
  const body: IncidentActionRequest = note ? { note } : {};
  return requestJson<Incident>(
    `/api/v1/incidents/${encodeURIComponent(incidentId)}/resolve`,
    {
      method: 'POST',
      token,
      body: JSON.stringify(body),
    },
  );
}
