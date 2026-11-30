import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import {
  AlertTriangle,
  Bell,
  CheckCircle2,
  Clock,
  LocateFixed,
  LocateOff,
  LogOut,
  MapPin,
  Radio,
  RefreshCw,
  Shield,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  Wifi,
  WifiOff,
} from 'lucide-react';
import {
  API_BASE_URL,
  ApiError,
  acknowledgeIncident,
  clearStoredToken,
  getMe,
  getStoredToken,
  listIncidents,
  listResponders,
  login,
  resolveIncident,
  setStoredToken,
  updateResponderAvailability,
  updateResponderLocation,
} from './api/client';
import type {
  Incident,
  IncidentStatus,
  ResponderProfile,
  UserClaims,
} from './contracts/types';
import {
  enqueueOfflineAction,
  flushOfflineQueue,
  getPendingActions,
} from './offline/queue';
import type { OfflineAction, OfflineActionHandlers } from './offline/queue';

const STALE_THRESHOLD_SECONDS = 60;
const INCIDENT_POLL_INTERVAL_MS = 5000;

function formatRelativeAge(isoTimestamp: string | null, nowMs: number): string {
  if (!isoTimestamp) {
    return 'Never';
  }
  const parsed = Date.parse(isoTimestamp);
  if (Number.isNaN(parsed)) {
    return 'Unknown';
  }
  const diffSec = Math.max(0, Math.floor((nowMs - parsed) / 1000));
  if (diffSec < 5) {
    return 'Just now';
  }
  if (diffSec < 60) {
    return `${diffSec}s ago`;
  }
  const mins = Math.floor(diffSec / 60);
  const remSec = diffSec % 60;
  if (mins < 60) {
    return `${mins}m ${remSec}s ago`;
  }
  const hours = Math.floor(mins / 60);
  return `${hours}h ${mins % 60}m ago`;
}

function getAgeSeconds(isoTimestamp: string | null, nowMs: number): number | null {
  if (!isoTimestamp) {
    return null;
  }
  const parsed = Date.parse(isoTimestamp);
  if (Number.isNaN(parsed)) {
    return null;
  }
  return Math.max(0, Math.floor((nowMs - parsed) / 1000));
}

function severityStyle(severity: string): { bg: string; border: string; text: string } {
  switch (severity.toLowerCase()) {
    case 'critical':
      return { bg: '#450a0a', border: '#ef4444', text: '#fecaca' };
    case 'high':
      return { bg: '#431407', border: '#f97316', text: '#fed7aa' };
    case 'medium':
      return { bg: '#422006', border: '#eab308', text: '#fef08a' };
    default:
      return { bg: '#0f172a', border: '#38bdf8', text: '#bae6fd' };
  }
}

function statusStyle(status: IncidentStatus): { bg: string; text: string } {
  switch (status) {
    case 'Created':
    case 'Notified':
      return { bg: '#7f1d1d', text: '#fecaca' };
    case 'Assigned':
      return { bg: '#78350f', text: '#fde68a' };
    case 'Acknowledged':
      return { bg: '#1e3a8a', text: '#bfdbfe' };
    case 'Resolved':
      return { bg: '#064e3b', text: '#a7f3d0' };
  }
}

export function App() {
  const [token, setToken] = useState<string | null>(() => getStoredToken());
  const [claims, setClaims] = useState<UserClaims | null>(null);
  const [responder, setResponder] = useState<ResponderProfile | null>(null);
  const [responderId, setResponderId] = useState<string>('');

  // Auth form state
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [authLoading, setAuthLoading] = useState(false);
  const [bootstrapping, setBootstrapping] = useState<boolean>(() => Boolean(getStoredToken()));

  // Responder status & explicit GPS consent state (default: false)
  const [available, setAvailable] = useState(false);
  const [availabilityBusy, setAvailabilityBusy] = useState(false);

  const [gpsConsent, setGpsConsent] = useState(false);
  const [gpsBusy, setGpsBusy] = useState(false);
  const [coords, setCoords] = useState<{ lat: number; lon: number } | null>(null);
  const [locationUpdatedAt, setLocationUpdatedAt] = useState<string | null>(null);
  const [gpsError, setGpsError] = useState<string | null>(null);

  // Incidents state
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [incidentsLoading, setIncidentsLoading] = useState(false);
  const [incidentFilter, setIncidentFilter] = useState<'active' | 'all'>('active');
  const [busyIncidentIds, setBusyIncidentIds] = useState<Record<string, boolean>>({});

  // Global error / status banner
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [nowMs, setNowMs] = useState<number>(() => Date.now());

  // Offline queue & Web Push state (Phase 5)
  const [isOnline, setIsOnline] = useState<boolean>(() =>
    typeof navigator !== 'undefined' ? navigator.onLine : true,
  );
  const [pendingActions, setPendingActions] = useState<OfflineAction[]>(() =>
    getPendingActions(),
  );
  const [syncingQueue, setSyncingQueue] = useState(false);
  const [pushPermission, setPushPermission] = useState<
    NotificationPermission | 'unsupported'
  >(() =>
    typeof window !== 'undefined' && 'Notification' in window
      ? Notification.permission
      : 'unsupported',
  );

  const watchIdRef = useRef<number | null>(null);
  const gpsConsentRef = useRef<boolean>(false);

  useEffect(() => {
    gpsConsentRef.current = gpsConsent;
  }, [gpsConsent]);

  // Tick every second so location freshness indicator updates live
  useEffect(() => {
    const id = window.setInterval(() => {
      setNowMs(Date.now());
    }, 1000);
    return () => window.clearInterval(id);
  }, []);

  const stopGeoWatch = useCallback(() => {
    if (watchIdRef.current !== null && 'geolocation' in navigator) {
      navigator.geolocation.clearWatch(watchIdRef.current);
      watchIdRef.current = null;
    }
  }, []);

  const handleSignOut = useCallback(
    (reason?: string) => {
      stopGeoWatch();
      clearStoredToken();
      setToken(null);
      setClaims(null);
      setResponder(null);
      setResponderId('');
      setAvailable(false);
      setGpsConsent(false);
      setCoords(null);
      setLocationUpdatedAt(null);
      setGpsError(null);
      setIncidents([]);
      setErrorBanner(reason ?? null);
    },
    [stopGeoWatch],
  );

  const handleApiError = useCallback(
    (err: unknown, fallback: string) => {
      if (err instanceof ApiError) {
        if (err.status === 401) {
          handleSignOut('Session expired or unauthorized. Please sign in again.');
          return;
        }
        setErrorBanner(err.detail);
        return;
      }
      if (err instanceof Error) {
        setErrorBanner(err.message);
        return;
      }
      setErrorBanner(fallback);
    },
    [handleSignOut],
  );

  const loadSessionAndProfile = useCallback(
    async (activeToken: string) => {
      const me = await getMe(activeToken);
      setClaims(me);

      let matched: ResponderProfile | null = null;
      try {
        const allResponders = await listResponders(activeToken);
        matched =
          allResponders.find(
            (r) => r.user_id === me.sub || r.responder_id === me.sub,
          ) ?? null;
      } catch {
        // Responder list endpoint may not be accessible for all roles; fallback to sub.
      }

      const resolvedId = matched?.responder_id ?? me.sub;
      setResponderId(resolvedId);
      if (matched) {
        setResponder(matched);
        setAvailable(matched.available);
        // Never auto-enable browser GPS watching without explicit user interaction
        // in this session; if backend had gps_consent=false, reflect it.
        if (!matched.gps_consent) {
          setGpsConsent(false);
          setCoords(null);
        }
        setLocationUpdatedAt(matched.location_updated_at);
      }
    },
    [],
  );

  const refreshIncidents = useCallback(
    async (activeToken: string) => {
      setIncidentsLoading(true);
      try {
        const data = await listIncidents(activeToken);
        setIncidents(data);
      } catch (err) {
        handleApiError(err, 'Failed to fetch incidents.');
      } finally {
        setIncidentsLoading(false);
      }
    },
    [handleApiError],
  );

  const offlineHandlers = useMemo<OfflineActionHandlers>(
    () => ({
      ack: (action, activeToken) =>
        acknowledgeIncident(action.target_id, activeToken),
      resolve: (action, activeToken) =>
        resolveIncident(action.target_id, activeToken),
      availability: (action, activeToken) =>
        updateResponderAvailability(
          action.target_id,
          Boolean(action.payload.available),
          activeToken,
        ),
    }),
    [],
  );

  const handleSyncNow = useCallback(
    async (explicitToken?: string) => {
      const activeToken = explicitToken ?? token;
      if (!activeToken || syncingQueue) {
        return;
      }
      if (typeof navigator !== 'undefined' && !navigator.onLine) {
        setErrorBanner(
          'Offline: queued actions will automatically sync when connectivity returns.',
        );
        return;
      }
      setSyncingQueue(true);
      try {
        const result = await flushOfflineQueue(activeToken, offlineHandlers);
        setPendingActions(result.remaining);
        if (result.succeeded > 0) {
          await Promise.allSettled([
            refreshIncidents(activeToken),
            loadSessionAndProfile(activeToken),
          ]);
        }
        if (result.failed > 0 && result.lastError) {
          setErrorBanner(
            `Synced ${result.succeeded} action(s); ${result.failed} failed: ${result.lastError}`,
          );
        }
      } finally {
        setSyncingQueue(false);
      }
    },
    [
      token,
      syncingQueue,
      offlineHandlers,
      refreshIncidents,
      loadSessionAndProfile,
    ],
  );

  const handleRequestPushPermission = async () => {
    if (typeof window === 'undefined' || !('Notification' in window)) {
      setPushPermission('unsupported');
      return;
    }
    try {
      const perm = await Notification.requestPermission();
      setPushPermission(perm);
    } catch {
      setPushPermission(Notification.permission);
    }
  };

  // Register Service Worker for Web Push notifications
  useEffect(() => {
    if (typeof navigator !== 'undefined' && 'serviceWorker' in navigator) {
      navigator.serviceWorker.register('/sw.js').catch(() => {
        // Ignore registration errors in environments without SW support.
      });
    }
  }, []);

  // Track online/offline status and auto-flush queue on reconnect
  useEffect(() => {
    const onOnline = () => {
      setIsOnline(true);
      if (token) {
        void handleSyncNow(token);
      }
    };
    const onOffline = () => {
      setIsOnline(false);
    };
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, [token, handleSyncNow]);

  // Bootstrap existing token on mount
  useEffect(() => {
    if (!token) {
      setBootstrapping(false);
      return;
    }

    let cancelled = false;
    (async () => {
      try {
        await loadSessionAndProfile(token);
        if (!cancelled) {
          await refreshIncidents(token);
        }
      } catch (err) {
        if (!cancelled) {
          handleApiError(err, 'Unable to restore session.');
        }
      } finally {
        if (!cancelled) {
          setBootstrapping(false);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [token, loadSessionAndProfile, refreshIncidents, handleApiError]);

  // Poll incidents while authenticated
  useEffect(() => {
    if (!token || !claims) {
      return;
    }
    const timer = window.setInterval(() => {
      void refreshIncidents(token);
    }, INCIDENT_POLL_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [token, claims, refreshIncidents]);

  // Cleanup geolocation watch on unmount
  useEffect(() => {
    return () => {
      stopGeoWatch();
    };
  }, [stopGeoWatch]);

  const handleLoginSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setErrorBanner(null);
    setAuthLoading(true);
    try {
      const res = await login({ username: username.trim(), password });
      setStoredToken(res.access_token);
      setToken(res.access_token);
      setPassword('');
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorBanner(err.detail);
      } else {
        handleApiError(err, 'Login failed.');
      }
    } finally {
      setAuthLoading(false);
    }
  };

  const handleToggleAvailability = async () => {
    if (!token || !responderId || availabilityBusy) {
      return;
    }
    setErrorBanner(null);
    const nextAvailable = !available;

    if (typeof navigator !== 'undefined' && navigator.onLine === false) {
      enqueueOfflineAction({
        action_type: 'availability',
        target_id: responderId,
        payload: { available: nextAvailable },
      });
      setPendingActions(getPendingActions());
      setAvailable(nextAvailable);
      return;
    }

    setAvailabilityBusy(true);
    try {
      const updated = await updateResponderAvailability(
        responderId,
        nextAvailable,
        token,
      );
      setResponder(updated);
      setAvailable(updated.available);
    } catch (err) {
      if (!(err instanceof ApiError)) {
        enqueueOfflineAction({
          action_type: 'availability',
          target_id: responderId,
          payload: { available: nextAvailable },
        });
        setPendingActions(getPendingActions());
        setAvailable(nextAvailable);
        setErrorBanner('Network unavailable: availability update queued for sync.');
      } else {
        handleApiError(err, 'Failed to update availability.');
      }
    } finally {
      setAvailabilityBusy(false);
    }
  };

  const transmitConsentedPosition = useCallback(
    async (lat: number, lon: number) => {
      if (!token || !responderId || !gpsConsentRef.current) {
        // Hard guard: never transmit coordinates without explicit consent.
        return;
      }
      const nowIso = new Date().toISOString();
      setCoords({ lat, lon });
      setLocationUpdatedAt(nowIso);
      setGpsError(null);
      try {
        const updated = await updateResponderLocation(
          responderId,
          {
            responder_id: responderId,
            lat,
            lon,
            gps_consent: true,
            location_updated_at: nowIso,
          },
          token,
        );
        setResponder(updated);
        if (updated.location_updated_at) {
          setLocationUpdatedAt(updated.location_updated_at);
        }
      } catch (err) {
        handleApiError(err, 'Failed to send location update.');
      }
    },
    [token, responderId, handleApiError],
  );

  const startGeoWatch = useCallback(() => {
    if (!('geolocation' in navigator)) {
      setGpsError('Geolocation is not supported by this browser.');
      return;
    }
    stopGeoWatch();
    setGpsError(null);

    watchIdRef.current = navigator.geolocation.watchPosition(
      (position) => {
        if (!gpsConsentRef.current) {
          return;
        }
        void transmitConsentedPosition(
          position.coords.latitude,
          position.coords.longitude,
        );
      },
      (geoErr) => {
        setGpsError(geoErr.message || 'Unable to acquire GPS fix.');
      },
      {
        enableHighAccuracy: true,
        maximumAge: 10000,
        timeout: 15000,
      },
    );
  }, [stopGeoWatch, transmitConsentedPosition]);

  const handleToggleGpsConsent = async () => {
    if (!token || !responderId || gpsBusy) {
      return;
    }
    setErrorBanner(null);
    setGpsError(null);

    if (!gpsConsent) {
      // Explicit opt-in
      gpsConsentRef.current = true;
      setGpsConsent(true);
      startGeoWatch();
      return;
    }

    // Instant consent withdrawal: stop watching, clear local coordinates, notify backend
    gpsConsentRef.current = false;
    setGpsConsent(false);
    stopGeoWatch();
    setCoords(null);
    setGpsBusy(true);
    const withdrawnAt = new Date().toISOString();
    setLocationUpdatedAt(withdrawnAt);

    try {
      const updated = await updateResponderLocation(
        responderId,
        {
          responder_id: responderId,
          lat: null,
          lon: null,
          gps_consent: false,
          location_updated_at: withdrawnAt,
        },
        token,
      );
      setResponder(updated);
      setLocationUpdatedAt(updated.location_updated_at);
    } catch (err) {
      handleApiError(err, 'Failed to withdraw GPS consent on server.');
    } finally {
      setGpsBusy(false);
    }
  };

  const handleManualLocationPing = () => {
    if (!gpsConsent || !('geolocation' in navigator)) {
      return;
    }
    setGpsError(null);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        if (!gpsConsentRef.current) {
          return;
        }
        void transmitConsentedPosition(
          position.coords.latitude,
          position.coords.longitude,
        );
      },
      (geoErr) => {
        setGpsError(geoErr.message || 'Failed to read current GPS position.');
      },
      { enableHighAccuracy: true, timeout: 10000 },
    );
  };

  const handleIncidentAction = async (
    incidentId: string,
    action: 'acknowledge' | 'resolve',
  ) => {
    if (!token) {
      return;
    }
    setErrorBanner(null);
    const queueActionType = action === 'acknowledge' ? 'ack' : 'resolve';

    if (typeof navigator !== 'undefined' && navigator.onLine === false) {
      enqueueOfflineAction({
        action_type: queueActionType,
        target_id: incidentId,
        payload: {},
      });
      setPendingActions(getPendingActions());
      return;
    }

    setBusyIncidentIds((prev) => ({ ...prev, [incidentId]: true }));
    try {
      const updated =
        action === 'acknowledge'
          ? await acknowledgeIncident(incidentId, token)
          : await resolveIncident(incidentId, token);
      setIncidents((prev) =>
        prev.map((item) => (item.incident_id === incidentId ? updated : item)),
      );
    } catch (err) {
      if (!(err instanceof ApiError)) {
        enqueueOfflineAction({
          action_type: queueActionType,
          target_id: incidentId,
          payload: {},
        });
        setPendingActions(getPendingActions());
        setErrorBanner(
          `Network unavailable: ${action} action queued for sync.`,
        );
      } else {
        handleApiError(err, `Failed to ${action} incident.`);
      }
    } finally {
      setBusyIncidentIds((prev) => ({ ...prev, [incidentId]: false }));
    }
  };

  const visibleIncidents = useMemo(() => {
    if (incidentFilter === 'all') {
      return incidents;
    }
    return incidents.filter((inc) => inc.status !== 'Resolved');
  }, [incidents, incidentFilter]);

  const activeCount = useMemo(
    () => incidents.filter((inc) => inc.status !== 'Resolved').length,
    [incidents],
  );

  const locationAgeSec = getAgeSeconds(locationUpdatedAt, nowMs);
  const isLocationStale =
    gpsConsent &&
    locationAgeSec !== null &&
    locationAgeSec > STALE_THRESHOLD_SECONDS;

  if (bootstrapping) {
    return (
      <div style={styles.page}>
        <div style={styles.centerBox}>
          <Shield size={36} color="#38bdf8" />
          <p style={{ marginTop: 12, color: '#cbd5e1' }}>
            Restoring Aegis Responder session...
          </p>
        </div>
      </div>
    );
  }

  if (!token || !claims) {
    return (
      <div style={styles.page}>
        <main style={styles.loginContainer}>
          <div style={styles.brandHeader}>
            <div style={styles.logoBadge}>
              <ShieldAlert size={28} color="#38bdf8" />
            </div>
            <div>
              <h1 style={styles.title}>Aegis Responder</h1>
              <p style={styles.subtitle}>Field Dispatch &amp; Incident PWA</p>
            </div>
          </div>

          {errorBanner && (
            <div role="alert" style={styles.errorBanner}>
              <AlertTriangle size={16} style={{ flexShrink: 0 }} />
              <span>{errorBanner}</span>
            </div>
          )}

          <form onSubmit={handleLoginSubmit} style={styles.card}>
            <h2 style={styles.cardTitle}>Sign In</h2>
            <label style={styles.label}>
              <span>Username</span>
              <input
                type="text"
                autoComplete="username"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="responder-01"
                style={styles.input}
              />
            </label>

            <label style={styles.label}>
              <span>Password</span>
              <input
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                style={styles.input}
              />
            </label>

            <button
              type="submit"
              disabled={authLoading}
              style={{
                ...styles.primaryButton,
                opacity: authLoading ? 0.65 : 1,
              }}
            >
              {authLoading ? 'Authenticating...' : 'Sign In'}
            </button>

            <p style={styles.metaText}>API: {API_BASE_URL}</p>
          </form>
        </main>
      </div>
    );
  }

  return (
    <div style={styles.page}>
      <header style={styles.topBar}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <ShieldCheck size={24} color="#38bdf8" />
          <div>
            <div style={{ fontWeight: 700, fontSize: 16, lineHeight: 1.2 }}>
              Aegis Responder
            </div>
            <div style={{ fontSize: 12, color: '#94a3b8' }}>
              {responder?.name ?? claims.username} · {claims.role.toUpperCase()}
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span
            aria-label={isOnline ? 'Network status: Online' : 'Network status: Offline'}
            style={{
              ...styles.pill,
              gap: 5,
              backgroundColor: isOnline ? '#064e3b' : '#7f1d1d',
              color: isOnline ? '#a7f3d0' : '#fecaca',
            }}
          >
            {isOnline ? <Wifi size={12} /> : <WifiOff size={12} />}
            {isOnline ? 'ONLINE' : 'OFFLINE'}
          </span>

          <button
            type="button"
            onClick={() => handleSignOut()}
            style={styles.iconButton}
            aria-label="Sign out"
            title="Sign out"
          >
            <LogOut size={18} />
          </button>
        </div>
      </header>

      <main style={styles.main}>
        {/* Offline Queue & Web Push Status Card */}
        <section style={styles.card} aria-label="Connectivity and Notifications">
          <div style={styles.rowBetween}>
            <div style={styles.rowInline}>
              <RefreshCw
                size={16}
                color={pendingActions.length > 0 ? '#fbbf24' : '#34d399'}
              />
              <span style={{ fontSize: 13, fontWeight: 700 }}>
                Pending Sync ({pendingActions.length})
              </span>
            </div>

            <button
              type="button"
              disabled={syncingQueue || pendingActions.length === 0 || !isOnline}
              onClick={() => void handleSyncNow()}
              style={{
                ...styles.secondaryButton,
                minHeight: 34,
                padding: '6px 12px',
                fontSize: 12,
                opacity:
                  syncingQueue || pendingActions.length === 0 || !isOnline
                    ? 0.5
                    : 1,
              }}
            >
              {syncingQueue ? 'Syncing...' : 'Sync Now'}
            </button>
          </div>

          <div
            style={{
              ...styles.rowBetween,
              borderTop: '1px solid #1e293b',
              paddingTop: 10,
            }}
          >
            <div style={styles.detailLabel}>
              <Bell size={14} />
              <span>Web Push Permission</span>
            </div>
            <div style={styles.rowInline}>
              <span
                style={{
                  ...styles.pill,
                  backgroundColor:
                    pushPermission === 'granted'
                      ? '#064e3b'
                      : pushPermission === 'denied'
                        ? '#7f1d1d'
                        : '#1e293b',
                  color:
                    pushPermission === 'granted'
                      ? '#a7f3d0'
                      : pushPermission === 'denied'
                        ? '#fecaca'
                        : '#cbd5e1',
                }}
              >
                {pushPermission.toUpperCase()}
              </span>
              {pushPermission === 'default' && (
                <button
                  type="button"
                  onClick={() => void handleRequestPushPermission()}
                  style={{
                    ...styles.secondaryButton,
                    minHeight: 30,
                    padding: '4px 10px',
                    fontSize: 11,
                  }}
                >
                  Enable
                </button>
              )}
            </div>
          </div>
        </section>
        {errorBanner && (
          <div role="alert" style={styles.errorBanner}>
            <AlertTriangle size={16} style={{ flexShrink: 0 }} />
            <span style={{ flex: 1 }}>{errorBanner}</span>
            <button
              type="button"
              onClick={() => setErrorBanner(null)}
              style={styles.dismissButton}
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Availability Card */}
        <section style={styles.card} aria-label="Responder Availability">
          <div style={styles.rowBetween}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <UserCheck
                size={20}
                color={available ? '#34d399' : '#94a3b8'}
              />
              <div>
                <div style={styles.sectionHeading}>Duty Availability</div>
                <div style={styles.metaText}>
                  {available
                    ? 'On-duty — eligible for dispatch'
                    : 'Off-duty — paused from dispatch'}
                </div>
              </div>
            </div>

            <button
              type="button"
              role="switch"
              aria-checked={available}
              disabled={availabilityBusy}
              onClick={() => void handleToggleAvailability()}
              style={{
                ...styles.switchTrack,
                backgroundColor: available ? '#059669' : '#334155',
                opacity: availabilityBusy ? 0.6 : 1,
              }}
            >
              <span
                style={{
                  ...styles.switchThumb,
                  transform: available ? 'translateX(22px)' : 'translateX(2px)',
                }}
              />
            </button>
          </div>
        </section>

        {/* Explicit GPS Consent & Freshness Card */}
        <section style={styles.card} aria-label="GPS Consent and Location">
          <div style={styles.rowBetween}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              {gpsConsent ? (
                <LocateFixed size={20} color="#38bdf8" />
              ) : (
                <LocateOff size={20} color="#94a3b8" />
              )}
              <div>
                <div style={styles.sectionHeading}>GPS Location Consent</div>
                <div style={styles.metaText}>
                  {gpsConsent
                    ? 'Consent active — sharing live coordinates'
                    : 'Consent withdrawn — zero coordinates sent'}
                </div>
              </div>
            </div>

            <button
              type="button"
              role="switch"
              aria-checked={gpsConsent}
              disabled={gpsBusy}
              onClick={() => void handleToggleGpsConsent()}
              style={{
                ...styles.switchTrack,
                backgroundColor: gpsConsent ? '#0284c7' : '#334155',
                opacity: gpsBusy ? 0.6 : 1,
              }}
            >
              <span
                style={{
                  ...styles.switchThumb,
                  transform: gpsConsent ? 'translateX(22px)' : 'translateX(2px)',
                }}
              />
            </button>
          </div>

          <div style={styles.gpsDetails}>
            <div style={styles.rowBetween}>
              <span style={styles.detailLabel}>
                <MapPin size={14} /> Coordinates
              </span>
              <span style={styles.detailValue}>
                {gpsConsent && coords
                  ? `${coords.lat.toFixed(5)}, ${coords.lon.toFixed(5)}`
                  : 'Hidden (consent required)'}
              </span>
            </div>

            <div style={styles.rowBetween}>
              <span style={styles.detailLabel}>
                <Clock size={14} /> Location Freshness
              </span>
              <span style={styles.rowInline}>
                <span
                  style={{
                    ...styles.pill,
                    backgroundColor: !gpsConsent
                      ? '#1e293b'
                      : !locationUpdatedAt
                        ? '#1e3a8a'
                        : isLocationStale
                          ? '#78350f'
                          : '#064e3b',
                    color: !gpsConsent
                      ? '#94a3b8'
                      : !locationUpdatedAt
                        ? '#bfdbfe'
                        : isLocationStale
                          ? '#fde68a'
                          : '#a7f3d0',
                  }}
                >
                  {!gpsConsent
                    ? 'WITHDRAWN'
                    : !locationUpdatedAt
                      ? 'WAITING'
                      : isLocationStale
                        ? 'STALE'
                        : 'FRESH'}
                </span>
                <span style={styles.detailValue}>
                  {formatRelativeAge(locationUpdatedAt, nowMs)}
                </span>
              </span>
            </div>

            {gpsConsent && (
              <button
                type="button"
                onClick={handleManualLocationPing}
                style={styles.secondaryButton}
              >
                <Radio size={15} />
                Send Location Ping Now
              </button>
            )}

            {gpsError && (
              <div style={styles.inlineWarning}>
                <AlertTriangle size={14} />
                <span>{gpsError}</span>
              </div>
            )}
          </div>
        </section>

        {/* Incidents List */}
        <section aria-label="Incidents">
          <div style={styles.incidentsHeader}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <h2 style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>
                Incidents
              </h2>
              <span style={styles.countBadge}>{activeCount} active</span>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <div style={styles.segmented}>
                <button
                  type="button"
                  onClick={() => setIncidentFilter('active')}
                  style={{
                    ...styles.segmentBtn,
                    backgroundColor:
                      incidentFilter === 'active' ? '#1e293b' : 'transparent',
                    color: incidentFilter === 'active' ? '#f8fafc' : '#94a3b8',
                  }}
                >
                  Active
                </button>
                <button
                  type="button"
                  onClick={() => setIncidentFilter('all')}
                  style={{
                    ...styles.segmentBtn,
                    backgroundColor:
                      incidentFilter === 'all' ? '#1e293b' : 'transparent',
                    color: incidentFilter === 'all' ? '#f8fafc' : '#94a3b8',
                  }}
                >
                  All
                </button>
              </div>

              <button
                type="button"
                onClick={() => void refreshIncidents(token)}
                disabled={incidentsLoading}
                style={styles.iconButton}
                aria-label="Refresh incidents"
                title="Refresh incidents"
              >
                <RefreshCw size={16} />
              </button>
            </div>
          </div>

          {visibleIncidents.length === 0 ? (
            <div style={styles.emptyState}>
              <CheckCircle2 size={28} color="#34d399" />
              <div style={{ fontWeight: 600, marginTop: 8 }}>
                {incidentFilter === 'active'
                  ? 'No active incidents'
                  : 'No incidents recorded'}
              </div>
              <div style={styles.metaText}>
                Auto-refreshing every 5 seconds
              </div>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              {visibleIncidents.map((inc) => {
                const sev = severityStyle(inc.severity);
                const st = statusStyle(inc.status);
                const isBusy = Boolean(busyIncidentIds[inc.incident_id]);
                const canAcknowledge =
                  inc.status !== 'Acknowledged' && inc.status !== 'Resolved';
                const canResolve = inc.status !== 'Resolved';

                return (
                  <article key={inc.incident_id} style={styles.incidentCard}>
                    <div style={styles.rowBetween}>
                      <span
                        style={{
                          ...styles.pill,
                          backgroundColor: sev.bg,
                          border: `1px solid ${sev.border}`,
                          color: sev.text,
                        }}
                      >
                        {inc.severity.toUpperCase()}
                      </span>
                      <span
                        style={{
                          ...styles.pill,
                          backgroundColor: st.bg,
                          color: st.text,
                        }}
                      >
                        {inc.status}
                      </span>
                    </div>

                    <div style={{ marginTop: 10 }}>
                      <div style={{ fontWeight: 700, fontSize: 15 }}>
                        {inc.title || `Zone ${inc.zone_id} Alert`}
                      </div>
                      <div style={styles.metaText}>
                        Zone: <strong>{inc.zone_id}</strong> · ID:{' '}
                        {inc.incident_id.slice(0, 8)} ·{' '}
                        {formatRelativeAge(inc.created_at, nowMs)}
                      </div>
                      {inc.description && (
                        <p
                          style={{
                            margin: '8px 0 0',
                            fontSize: 13,
                            color: '#cbd5e1',
                            lineHeight: 1.45,
                          }}
                        >
                          {inc.description}
                        </p>
                      )}
                    </div>

                    {(canAcknowledge || canResolve) && (
                      <div style={styles.actionRow}>
                        {canAcknowledge && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() =>
                              void handleIncidentAction(
                                inc.incident_id,
                                'acknowledge',
                              )
                            }
                            style={{
                              ...styles.ackButton,
                              opacity: isBusy ? 0.6 : 1,
                            }}
                          >
                            Acknowledge
                          </button>
                        )}
                        {canResolve && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() =>
                              void handleIncidentAction(
                                inc.incident_id,
                                'resolve',
                              )
                            }
                            style={{
                              ...styles.resolveButton,
                              opacity: isBusy ? 0.6 : 1,
                            }}
                          >
                            Resolve
                          </button>
                        )}
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  page: {
    minHeight: '100vh',
    backgroundColor: '#020617',
    color: '#f8fafc',
    fontFamily:
      '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
  },
  centerBox: {
    minHeight: '100vh',
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 24,
  },
  loginContainer: {
    maxWidth: 420,
    margin: '0 auto',
    padding: '40px 16px',
    display: 'flex',
    flexDirection: 'column',
    gap: 16,
  },
  brandHeader: {
    display: 'flex',
    alignItems: 'center',
    gap: 12,
    marginBottom: 8,
  },
  logoBadge: {
    width: 48,
    height: 48,
    borderRadius: 12,
    backgroundColor: '#0f172a',
    border: '1px solid #1e293b',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
  },
  title: {
    margin: 0,
    fontSize: 22,
    fontWeight: 700,
  },
  subtitle: {
    margin: '2px 0 0',
    fontSize: 13,
    color: '#94a3b8',
  },
  topBar: {
    position: 'sticky',
    top: 0,
    zIndex: 20,
    backgroundColor: '#0f172a',
    borderBottom: '1px solid #1e293b',
    padding: '12px 16px',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  main: {
    maxWidth: 560,
    margin: '0 auto',
    padding: '16px 14px 36px',
    display: 'flex',
    flexDirection: 'column',
    gap: 14,
  },
  card: {
    backgroundColor: '#0f172a',
    border: '1px solid #1e293b',
    borderRadius: 14,
    padding: 16,
    display: 'flex',
    flexDirection: 'column',
    gap: 12,
  },
  cardTitle: {
    margin: 0,
    fontSize: 18,
    fontWeight: 700,
  },
  sectionHeading: {
    fontWeight: 700,
    fontSize: 15,
  },
  metaText: {
    fontSize: 12,
    color: '#94a3b8',
    marginTop: 2,
  },
  label: {
    display: 'flex',
    flexDirection: 'column',
    gap: 6,
    fontSize: 13,
    fontWeight: 600,
    color: '#cbd5e1',
  },
  input: {
    backgroundColor: '#020617',
    border: '1px solid #334155',
    borderRadius: 10,
    padding: '12px 14px',
    color: '#f8fafc',
    fontSize: 15,
    outline: 'none',
  },
  primaryButton: {
    marginTop: 4,
    backgroundColor: '#0284c7',
    color: '#ffffff',
    border: 'none',
    borderRadius: 10,
    padding: '13px 16px',
    fontSize: 15,
    fontWeight: 700,
    cursor: 'pointer',
    minHeight: 46,
  },
  secondaryButton: {
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    backgroundColor: '#1e293b',
    color: '#e2e8f0',
    border: '1px solid #334155',
    borderRadius: 10,
    padding: '10px 12px',
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
    minHeight: 42,
  },
  iconButton: {
    backgroundColor: '#1e293b',
    color: '#e2e8f0',
    border: '1px solid #334155',
    borderRadius: 10,
    width: 40,
    height: 40,
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    cursor: 'pointer',
  },
  rowBetween: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
  },
  rowInline: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: 8,
  },
  switchTrack: {
    width: 48,
    height: 28,
    borderRadius: 999,
    border: 'none',
    padding: 0,
    position: 'relative',
    cursor: 'pointer',
    flexShrink: 0,
    transition: 'background-color 150ms ease',
  },
  switchThumb: {
    display: 'block',
    width: 24,
    height: 24,
    borderRadius: '50%',
    backgroundColor: '#ffffff',
    transition: 'transform 150ms ease',
  },
  gpsDetails: {
    borderTop: '1px solid #1e293b',
    paddingTop: 12,
    display: 'flex',
    flexDirection: 'column',
    gap: 10,
  },
  detailLabel: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: 6,
    fontSize: 12,
    color: '#94a3b8',
  },
  detailValue: {
    fontSize: 12,
    fontWeight: 600,
    color: '#e2e8f0',
    fontVariantNumeric: 'tabular-nums',
  },
  pill: {
    display: 'inline-flex',
    alignItems: 'center',
    borderRadius: 999,
    padding: '3px 9px',
    fontSize: 11,
    fontWeight: 700,
    letterSpacing: '0.03em',
  },
  inlineWarning: {
    display: 'flex',
    alignItems: 'center',
    gap: 6,
    fontSize: 12,
    color: '#fde68a',
    backgroundColor: '#422006',
    border: '1px solid #eab308',
    borderRadius: 8,
    padding: '8px 10px',
  },
  errorBanner: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    fontSize: 13,
    color: '#fecaca',
    backgroundColor: '#450a0a',
    border: '1px solid #ef4444',
    borderRadius: 10,
    padding: '10px 12px',
  },
  dismissButton: {
    backgroundColor: 'transparent',
    color: '#fecaca',
    border: '1px solid #ef4444',
    borderRadius: 6,
    padding: '4px 8px',
    fontSize: 11,
    fontWeight: 600,
    cursor: 'pointer',
  },
  incidentsHeader: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: 10,
  },
  countBadge: {
    backgroundColor: '#1e293b',
    color: '#38bdf8',
    borderRadius: 999,
    padding: '2px 8px',
    fontSize: 12,
    fontWeight: 700,
  },
  segmented: {
    display: 'inline-flex',
    backgroundColor: '#0f172a',
    border: '1px solid #1e293b',
    borderRadius: 10,
    padding: 3,
  },
  segmentBtn: {
    border: 'none',
    borderRadius: 7,
    padding: '6px 10px',
    fontSize: 12,
    fontWeight: 600,
    cursor: 'pointer',
  },
  emptyState: {
    backgroundColor: '#0f172a',
    border: '1px dashed #334155',
    borderRadius: 14,
    padding: 28,
    textAlign: 'center',
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
  },
  incidentCard: {
    backgroundColor: '#0f172a',
    border: '1px solid #1e293b',
    borderRadius: 14,
    padding: 16,
  },
  actionRow: {
    display: 'flex',
    gap: 10,
    marginTop: 14,
  },
  ackButton: {
    flex: 1,
    minHeight: 44,
    backgroundColor: '#1d4ed8',
    color: '#ffffff',
    border: 'none',
    borderRadius: 10,
    fontSize: 14,
    fontWeight: 700,
    cursor: 'pointer',
  },
  resolveButton: {
    flex: 1,
    minHeight: 44,
    backgroundColor: '#059669',
    color: '#ffffff',
    border: 'none',
    borderRadius: 10,
    fontSize: 14,
    fontWeight: 700,
    cursor: 'pointer',
  },
};

export default App;
