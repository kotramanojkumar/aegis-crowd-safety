import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  Activity,
  FlaskConical,
  LayoutGrid,
  Lock,
  LogOut,
  MapPin,
  Moon,
  Radio,
  RefreshCw,
  Shield,
  ShieldAlert,
  Sliders,
  Sun,
  Video,
  BarChart3,
} from 'lucide-react';
import './styles/tokens.css';
import { apiClient, ApiError } from './api/client';
import { useAegisWebSocket } from './api/useAegisWebSocket';
import { AnalyticsPanel } from './components/AnalyticsPanel';
import { CameraWall } from './components/CameraWall';
import { IncidentPanel } from './components/IncidentPanel';
import { KpiStrip } from './components/KpiStrip';
import { PhonePairCapture } from './components/PhonePairCapture';
import { VenueMap } from './components/VenueMap';
import { ZoneSettingsPanel } from './components/ZoneSettingsPanel';
import type {
  AnalyticsSummary,
  Camera,
  CameraRegisterRequest,
  Incident,
  Responder,
  UserClaims,
  WsEvent,
  Zone,
  ZoneType,
} from './contracts/types';

type NavTab = 'overview' | 'cameras' | 'map' | 'incidents' | 'zones' | 'analytics';

const TOKEN_STORAGE_KEY = 'aegis_jwt_token';

function upsertById<T>(
  list: T[],
  item: T,
  getId: (entry: T) => string,
): T[] {
  const id = getId(item);
  const idx = list.findIndex((entry) => getId(entry) === id);
  if (idx === -1) {
    return [item, ...list];
  }
  const next = list.slice();
  next[idx] = item;
  return next;
}

export function App() {
  const [pairToken, setPairToken] = useState<string | null>(() => {
    if (typeof window === 'undefined') return null;
    const params = new URLSearchParams(window.location.search);
    return params.get('pair_token') || (window.location.pathname === '/pair' ? params.get('token') : null);
  });
  const [token, setToken] = useState<string | null>(() => {
    try {
      return sessionStorage.getItem(TOKEN_STORAGE_KEY);
    } catch {
      return null;
    }
  });
  const [user, setUser] = useState<UserClaims | null>(null);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [authError, setAuthError] = useState<string | null>(null);
  const [authBusy, setAuthBusy] = useState(false);

  const [activeTab, setActiveTab] = useState<NavTab>('overview');
  const [zones, setZones] = useState<Zone[]>([]);
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [responders, setResponders] = useState<Responder[]>([]);
  const [analytics, setAnalytics] = useState<AnalyticsSummary | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);
  const [deploymentMode, setDeploymentMode] = useState<'local' | 'cloud' | 'hybrid'>('local');
  const [lastSyncAt, setLastSyncAt] = useState<string | null>(null);
  const [backendOnline, setBackendOnline] = useState<boolean>(true);
  const [seeding, setSeeding] = useState(false);
  const [theme, setTheme] = useState<'dark' | 'light'>(() => {
    try {
      return localStorage.getItem('aegis_theme') === 'light' ? 'light' : 'dark';
    } catch {
      return 'dark';
    }
  });

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    try {
      localStorage.setItem('aegis_theme', theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  const fetchAll = useCallback(async () => {
    if (!token) return;
    apiClient.setToken(token);
    setSyncError(null);
    try {
      const me = await apiClient.getMe();
      setUser(me);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        sessionStorage.removeItem(TOKEN_STORAGE_KEY);
        apiClient.setToken(null);
        setToken(null);
        setUser(null);
        return;
      }
    }

    const results = await Promise.allSettled([
      apiClient.listZones(),
      apiClient.listCameras(),
      apiClient.listIncidents(),
      apiClient.listResponders(),
      apiClient.getAnalyticsSummary(),
      apiClient.getSyncStatus(),
    ]);

    const anyFulfilled = results.some((r) => r.status === 'fulfilled');
    setBackendOnline(anyFulfilled);
    if (results[0].status === 'fulfilled') setZones(results[0].value);
    if (results[1].status === 'fulfilled') setCameras(results[1].value);
    if (results[2].status === 'fulfilled') setIncidents(results[2].value);
    if (results[3].status === 'fulfilled') setResponders(results[3].value);
    if (results[4].status === 'fulfilled') setAnalytics(results[4].value);
    if (results[5].status === 'fulfilled') {
      setDeploymentMode(results[5].value.deployment_mode);
      const latestEdgeSync = results[5].value.edges
        .map((e) => e.last_sync_at)
        .filter((ts): ts is string => Boolean(ts))
        .sort()
        .pop() ?? null;
      setLastSyncAt(latestEdgeSync);
    }

    const failures = results.filter((r) => r.status === 'rejected');
    if (failures.length === results.length) {
      setSyncError('Backend API unreachable or Phase 3 endpoints unavailable.');
    }
  }, [token]);

  useEffect(() => {
    void fetchAll();
  }, [fetchAll]);

  const handleWsEvent = useCallback((event: WsEvent) => {
    switch (event.type) {
      case 'snapshot':
        setZones(event.payload.zones);
        setCameras(event.payload.cameras);
        setIncidents(event.payload.incidents);
        setResponders(event.payload.responders);
        if (event.payload.analytics !== undefined) {
          setAnalytics(event.payload.analytics);
        }
        break;
      case 'zone_update':
        setZones((prev) => upsertById(prev, event.payload, (z) => z.zone_id));
        break;
      case 'camera_update':
        setCameras((prev) => upsertById(prev, event.payload, (c) => c.camera_id));
        break;
      case 'camera_removed':
        setCameras((prev) =>
          prev.filter((c) => c.camera_id !== event.payload.camera_id),
        );
        break;
      case 'incident_update':
        setIncidents((prev) => upsertById(prev, event.payload, (i) => i.incident_id));
        break;
      case 'responder_update':
        setResponders((prev) =>
          upsertById(prev, event.payload, (r) => r.responder_id),
        );
        break;
      case 'telemetry_update':
        setCameras((prev) =>
          prev.map((cam) =>
            cam.camera_id === event.payload.camera_id
              ? {
                  ...cam,
                  person_count: event.payload.person_count,
                  last_frame_at: event.payload.ts,
                }
              : cam,
          ),
        );
        break;
      case 'heartbeat':
        break;
    }
  }, []);

  const wsState = useAegisWebSocket({
    token,
    enabled: Boolean(token),
    onEvent: handleWsEvent,
  });

  const handleLogin = async (e: FormEvent) => {
    e.preventDefault();
    setAuthBusy(true);
    setAuthError(null);
    try {
      const res = await apiClient.login({ username: username.trim(), password });
      sessionStorage.setItem(TOKEN_STORAGE_KEY, res.access_token);
      setToken(res.access_token);
      setPassword('');
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setAuthBusy(false);
    }
  };

  const handleLogout = () => {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    apiClient.setToken(null);
    setToken(null);
    setUser(null);
    setZones([]);
    setCameras([]);
    setIncidents([]);
    setResponders([]);
    setAnalytics(null);
  };

  const handleSeedGhat = async () => {
    setSeeding(true);
    setSyncError(null);
    try {
      await apiClient.seedGhatScenario();
      await fetchAll();
    } catch (err) {
      setSyncError(
        err instanceof Error ? err.message : 'Failed to load simulated scenario',
      );
    } finally {
      setSeeding(false);
    }
  };

  const handleRegisterCamera = async (payload: CameraRegisterRequest) => {
    const created = await apiClient.registerCamera(payload);
    setCameras((prev) => upsertById(prev, created, (c) => c.camera_id));
  };

  const handleRemoveCamera = async (cameraId: string) => {
    await apiClient.removeCamera(cameraId);
    setCameras((prev) => prev.filter((c) => c.camera_id !== cameraId));
  };

  const handleReconnectCamera = async (cameraId: string) => {
    const updated = await apiClient.reconnectCamera(cameraId);
    setCameras((prev) => upsertById(prev, updated, (c) => c.camera_id));
  };

  const handleAcknowledge = async (incidentId: string) => {
    const updated = await apiClient.acknowledgeIncident(incidentId);
    setIncidents((prev) => upsertById(prev, updated, (i) => i.incident_id));
  };

  const handleAssign = async (incidentId: string, responderId: string) => {
    const updated = await apiClient.assignIncident(incidentId, responderId);
    setIncidents((prev) => upsertById(prev, updated, (i) => i.incident_id));
  };

  const handleResolve = async (incidentId: string) => {
    const updated = await apiClient.resolveIncident(incidentId);
    setIncidents((prev) => upsertById(prev, updated, (i) => i.incident_id));
  };

  const handleCreateZone = async (payload: {
    code: string;
    name: string;
    zone_type: ZoneType;
    capacity: number;
    area_m2: number;
    polygon: [number, number][];
  }) => {
    await apiClient.createZone(payload);
    await fetchAll();
  };

  const handleUpdateZone = async (
    zoneId: string,
    payload: {
      name?: string;
      zone_type?: ZoneType;
      capacity?: number;
      area_m2?: number;
    },
  ) => {
    await apiClient.updateZone(zoneId, payload);
    await fetchAll();
  };

  if (pairToken) {
    return (
      <PhonePairCapture
        pairToken={pairToken}
        onExit={() => {
          setPairToken(null);
          if (typeof window !== 'undefined') {
            window.history.replaceState({}, '', '/');
          }
        }}
      />
    );
  }

  if (!token) {
    return (
      <div
        className="aegis-shell"
        style={{ alignItems: 'center', justifyContent: 'center', padding: 20 }}
      >
        <div
          className="aegis-panel"
          style={{ width: '100%', maxWidth: 400, padding: 24, gap: 16 }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <Shield size={24} color="var(--accent-primary)" />
            <div>
              <div className="aegis-brand-title">AEGIS CROWD SAFETY</div>
              <div className="aegis-brand-sub">Operational Command &amp; Control</div>
            </div>
          </div>

          <p style={{ margin: 0, fontSize: 12, color: 'var(--text-secondary)' }}>
            Sign in with your operator JWT credentials to access live telemetry,
            cameras, tactical map, and incident dispatch.
          </p>

          {authError && (
            <div
              role="alert"
              style={{
                padding: '8px 12px',
                borderRadius: 'var(--radius-sm)',
                backgroundColor: 'var(--status-critical-bg)',
                border: '1px solid var(--status-critical-border)',
                color: '#FCA5A5',
                fontSize: 12,
              }}
            >
              {authError}
            </div>
          )}

          <form
            onSubmit={handleLogin}
            style={{ display: 'flex', flexDirection: 'column', gap: 12 }}
          >
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12 }}>
              <span style={{ color: 'var(--text-secondary)' }}>Username</span>
              <input
                className="input"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="admin"
                autoComplete="username"
                required
              />
            </label>

            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12 }}>
              <span style={{ color: 'var(--text-secondary)' }}>Password</span>
              <input
                className="input"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                autoComplete="current-password"
                required
              />
            </label>

            <button type="submit" className="btn btn-primary" disabled={authBusy}>
              <Lock size={14} />
              <span>{authBusy ? 'Authenticating...' : 'Sign In to Command Center'}</span>
            </button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="aegis-shell">
      <header className="aegis-topbar">
        <div className="aegis-brand">
          <Shield size={20} color="var(--accent-primary)" />
          <div>
            <div className="aegis-brand-title">AEGIS CROWD SAFETY</div>
            <div className="aegis-brand-sub">
              Godavari Pushkaralu 2027 · RMC / RTIH ICCC
              {user ? ` · ${user.username} (${user.role})` : ''}
            </div>
          </div>
        </div>

        <nav className="tab-bar" aria-label="Command Center Views">
          <button
            type="button"
            className={`tab-btn ${activeTab === 'overview' ? 'active' : ''}`}
            onClick={() => setActiveTab('overview')}
          >
            <LayoutGrid size={14} />
            <span>Overview</span>
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'cameras' ? 'active' : ''}`}
            onClick={() => setActiveTab('cameras')}
          >
            <Video size={14} />
            <span>Cameras</span>
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'map' ? 'active' : ''}`}
            onClick={() => setActiveTab('map')}
          >
            <MapPin size={14} />
            <span>Map</span>
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'incidents' ? 'active' : ''}`}
            onClick={() => setActiveTab('incidents')}
          >
            <ShieldAlert size={14} />
            <span>Incidents</span>
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'zones' ? 'active' : ''}`}
            onClick={() => setActiveTab('zones')}
          >
            <Sliders size={14} />
            <span>Zones &amp; Capacity</span>
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'analytics' ? 'active' : ''}`}
            onClick={() => setActiveTab('analytics')}
          >
            <BarChart3 size={14} />
            <span>Analytics</span>
          </button>
        </nav>

        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <span
            className="badge badge-normal"
            title="Section 10 Governance: No facial recognition; frames processed strictly in RAM and never stored"
          >
            <Lock size={11} />
            <span>PRIVACY: RAM-ONLY (NO FR)</span>
          </span>

          <span
            className="badge badge-normal"
            title={`Active backend deployment mode: ${deploymentMode.toUpperCase()}`}
          >
            <span>MODE: {deploymentMode.toUpperCase()}</span>
          </span>

          <span
            className={`badge ${
              !backendOnline
                ? 'badge-critical'
                : syncError
                  ? 'badge-warning'
                  : 'badge-normal'
            }`}
            title={
              lastSyncAt
                ? `Last sync: ${lastSyncAt}`
                : 'No outbound edge sync received yet'
            }
          >
            <span>
              {!backendOnline
                ? 'OFFLINE'
                : syncError
                  ? 'SYNC FAILED'
                  : wsState.status === 'connected'
                    ? 'CONNECTED'
                    : 'SYNC PENDING'}
            </span>
          </span>

          <span
            className={`badge ${
              wsState.status === 'connected'
                ? 'badge-normal'
                : wsState.status === 'reconnecting' || wsState.status === 'connecting'
                  ? 'badge-warning'
                  : 'badge-critical'
            }`}
            title={
              wsState.lastMessageAt
                ? `Last WS message: ${wsState.lastMessageAt}`
                : 'WebSocket telemetry stream'
            }
          >
            <Radio size={11} />
            <span>WS: {wsState.status}</span>
          </span>

          <button
            type="button"
            className="btn btn-simulated btn-sm"
            onClick={handleSeedGhat}
            disabled={seeding}
          >
            <FlaskConical size={13} />
            <span>
              {seeding ? 'Loading...' : 'Load Godavari Pushkaralu Kotilingala Ghat (RMC Pilot)'}
            </span>
          </button>

          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
            title={`Switch to ${theme === 'dark' ? 'Light' : 'Dark'} Mode`}
          >
            {theme === 'dark' ? <Sun size={13} /> : <Moon size={13} />}
            <span>{theme === 'dark' ? 'Light' : 'Dark'}</span>
          </button>

          <button
            type="button"
            className="btn btn-sm"
            onClick={() => void fetchAll()}
            title="Refresh snapshot from backend"
          >
            <RefreshCw size={13} />
          </button>

          <button type="button" className="btn btn-sm" onClick={handleLogout}>
            <LogOut size={13} />
            <span>Sign Out</span>
          </button>
        </div>
      </header>

      <main className="aegis-main">
        {syncError && (
          <div
            role="alert"
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 8,
              padding: '10px 14px',
              borderRadius: 'var(--radius-sm)',
              backgroundColor: 'var(--status-warning-bg)',
              border: '1px solid var(--status-warning-border)',
              color: '#FDE68A',
              fontSize: 12,
            }}
          >
            <Activity size={14} />
            <span>{syncError}</span>
          </div>
        )}

        <KpiStrip
          cameras={cameras}
          zones={zones}
          incidents={incidents}
          responders={responders}
        />

        {activeTab === 'overview' && (
          <>
            <div className="command-grid">
              <VenueMap
                zones={zones}
                cameras={cameras}
                responders={responders}
                incidents={incidents}
              />
              <CameraWall
                cameras={cameras}
                zones={zones}
                onRegisterCamera={handleRegisterCamera}
                onRemoveCamera={handleRemoveCamera}
                onReconnectCamera={handleReconnectCamera}
                onRefresh={fetchAll}
              />
            </div>

            <IncidentPanel
              incidents={incidents}
              responders={responders}
              onAcknowledge={handleAcknowledge}
              onAssign={handleAssign}
              onResolve={handleResolve}
            />

            <ZoneSettingsPanel
              zones={zones}
              canEdit={user?.role === 'admin' || user?.role === 'supervisor'}
              onCreateZone={handleCreateZone}
              onUpdateZone={handleUpdateZone}
            />

            <AnalyticsPanel analytics={analytics} zones={zones} />
          </>
        )}

        {activeTab === 'cameras' && (
          <CameraWall
            cameras={cameras}
            zones={zones}
            onRegisterCamera={handleRegisterCamera}
            onRemoveCamera={handleRemoveCamera}
            onReconnectCamera={handleReconnectCamera}
            onRefresh={fetchAll}
          />
        )}

        {activeTab === 'map' && (
          <VenueMap
            zones={zones}
            cameras={cameras}
            responders={responders}
            incidents={incidents}
          />
        )}

        {activeTab === 'incidents' && (
          <IncidentPanel
            incidents={incidents}
            responders={responders}
            onAcknowledge={handleAcknowledge}
            onAssign={handleAssign}
            onResolve={handleResolve}
          />
        )}

        {activeTab === 'zones' && (
          <ZoneSettingsPanel
            zones={zones}
            canEdit={user?.role === 'admin' || user?.role === 'supervisor'}
            onCreateZone={handleCreateZone}
            onUpdateZone={handleUpdateZone}
          />
        )}

        {activeTab === 'analytics' && (
          <AnalyticsPanel analytics={analytics} zones={zones} />
        )}
      </main>
    </div>
  );
}

export default App;
