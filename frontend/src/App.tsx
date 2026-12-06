import { Suspense, lazy, useEffect, useState } from "react";
import {
  LogOut,
  Lock,
  CheckCircle2,
  AlertTriangle,
  Layers,
  Bell,
  BarChart3,
  Sun,
  Moon,
  LayoutDashboard,
  Menu,
  Maximize2,
  Minimize2,
  Eye,
  EyeOff,
  X,
  Building2,
  ShieldAlert,
  Users,
  UserCog,
  Activity,
  BookOpen,
} from "lucide-react";
import type { LiveTelemetry } from "./ZonesPanel";
import { MagnificationDock, type DockItemData } from "./components/MagnificationDock";
import { LandingPage } from "./LandingPage";

const AccountPanel = lazy(() => import("./AccountPanel").then((m) => ({ default: m.AccountPanel })));
const SystemHealthPanel = lazy(() => import("./SystemHealthPanel").then((m) => ({ default: m.SystemHealthPanel })));
const CameraWall = lazy(() => import("./CameraWall").then((m) => ({ default: m.CameraWall })));
const ZonesPanel = lazy(() => import("./ZonesPanel").then((m) => ({ default: m.ZonesPanel })));
const AlertsPanel = lazy(() => import("./AlertsPanel").then((m) => ({ default: m.AlertsPanel })));
const PhoneConnect = lazy(() => import("./PhoneConnect").then((m) => ({ default: m.PhoneConnect })));
const ResponderPage = lazy(() => import("./ResponderPage").then((m) => ({ default: m.ResponderPage })));
const ResponderPwaApp = lazy(() => import("./ResponderPwaApp").then((m) => ({ default: m.ResponderPwaApp })));
const AnalyticsPanel = lazy(() => import("./AnalyticsPanel").then((m) => ({ default: m.AnalyticsPanel })));
const DebugPage = lazy(() => import("./DebugPage").then((m) => ({ default: m.DebugPage })));
const ATZRIPanel = lazy(() => import("./ATZRIPanel").then((m) => ({ default: m.ATZRIPanel })));
const OverviewPanel = lazy(() => import("./OverviewPanel").then((m) => ({ default: m.OverviewPanel })));
const GroupsPanel = lazy(() => import("./GroupsPanel").then((m) => ({ default: m.GroupsPanel })));
const IncidentsPanel = lazy(() => import("./IncidentsPanel").then((m) => ({ default: m.IncidentsPanel })));
const OrgsVenuesPanel = lazy(() => import("./OrgsVenuesPanel").then((m) => ({ default: m.OrgsVenuesPanel })));
const PlaybooksPanel = lazy(() => import("./PlaybooksPanel").then((m) => ({ default: m.PlaybooksPanel })));
const RespondersPanel = lazy(() => import("./RespondersPanel").then((m) => ({ default: m.RespondersPanel })));

interface AuthStatus {
  initialized: boolean;
  totp_required: boolean;
}

interface PublicHealth {
  status: string;
  service: string;
  db: string;
  redis: string;
}

interface HealthData {
  status: string;
  uptime_seconds: number;
  cpu_percent: number;
  memory_percent: number;
  cameras: { total: number; online: number; degraded: number; offline: number };
}

type NavTab =
  | "overview"
  | "cameras"
  | "groups"
  | "zones"
  | "atzri"
  | "alerts"
  | "incidents"
  | "playbooks"
  | "responders"
  | "orgs"
  | "analytics"
  | "account"
  | "health";

export default function App() {
  if (window.location.pathname === "/connect") {
    return (
      <Suspense fallback={<div className="min-h-screen bg-[#0f212d] text-slate-300 p-6 text-sm">Loading mobile pairing…</div>}>
        <PhoneConnect />
      </Suspense>
    );
  }
  if (window.location.pathname === "/responder") {
    return (
      <Suspense fallback={<div className="min-h-screen bg-[#0f212d] text-slate-300 p-6 text-sm">Loading Responder PWA…</div>}>
        <ResponderPwaApp />
      </Suspense>
    );
  }
  if (window.location.pathname.startsWith("/respond/")) {
    const respToken = window.location.pathname.replace("/respond/", "");
    return (
      <Suspense fallback={<div className="min-h-screen bg-[#0f212d] text-slate-300 p-6 text-sm">Loading incident dispatch…</div>}>
        <ResponderPage token={respToken} />
      </Suspense>
    );
  }

  const [authStatus, setAuthStatus] = useState<AuthStatus | null>(null);
  const [publicHealth, setPublicHealth] = useState<PublicHealth | null>(null);
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem("cs_token"));
  const [username, setUsername] = useState("operator");
  const [password, setPassword] = useState("");
  const [venueName, setVenueName] = useState("Central Station Concourse");
  const [totpCode, setTotpCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [health, setHealth] = useState<HealthData | null>(null);
  const [live, setLive] = useState<LiveTelemetry | null>(null);
  const [wsStatus, setWsStatus] = useState<"connecting" | "live" | "offline">("connecting");
  const [lastLiveAt, setLastLiveAt] = useState<string | null>(null);

  const initialTab = (new URLSearchParams(window.location.search).get("tab") || "overview") as NavTab;
  const [tab, setTab] = useState<NavTab>(initialTab);
  const [selectedGroupId, setSelectedGroupId] = useState<string | null>(null);
  const [venuesList, setVenuesList] = useState<Array<{ id: string; name: string }>>([]);
  const [activeVenueId, setActiveVenueId] = useState<string>("");
  const [darkMode, setDarkMode] = useState(true);
  const [sidebarOpen, setSidebarOpen] = useState(() =>
    typeof window !== "undefined" ? window.innerWidth >= 1024 : true
  );
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [loginOpen, setLoginOpen] = useState(() =>
    typeof window !== "undefined" ? window.location.pathname === "/debug" : false
  );
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [showTerms, setShowTerms] = useState(false);
  const [clock, setClock] = useState(() => new Date().toLocaleTimeString());

  useEffect(() => {
    const timer = setInterval(() => setClock(new Date().toLocaleTimeString()), 1000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    const onResize = () => {
      if (window.innerWidth < 900) setSidebarOpen(false);
    };
    const onFsChange = () => setIsFullscreen(Boolean(document.fullscreenElement));
    window.addEventListener("resize", onResize);
    document.addEventListener("fullscreenchange", onFsChange);
    return () => {
      window.removeEventListener("resize", onResize);
      document.removeEventListener("fullscreenchange", onFsChange);
    };
  }, []);

  function toggleFullscreen() {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.().catch(() => {});
    } else {
      document.exitFullscreen?.().catch(() => {});
    }
  }

  useEffect(() => {
    fetch("/api/v1/auth/status")
      .then((r) => r.json())
      .then((data: AuthStatus) => setAuthStatus(data))
      .catch(() => setError("Unable to reach backend service"));
    fetch("/healthz")
      .then((r) => (r.ok ? r.json() : null))
      .then((data: PublicHealth | null) => {
        if (data) setPublicHealth(data);
      })
      .catch(() => {});
  }, []);

  async function refreshLiveTelemetry() {
    if (!token) return;
    const qs = activeVenueId ? `?venue_id=${encodeURIComponent(activeVenueId)}` : "";
    try {
      const r = await fetch(`/api/v1/analytics/live${qs}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (r.ok) {
        setLive(await r.json());
        setLastLiveAt(new Date().toISOString());
      }
    } catch {
      // ignore transient refresh failure
    }
  }

  useEffect(() => {
    if (!token) return;
    const headers = { Authorization: `Bearer ${token}` };
    const qs = activeVenueId ? `?venue_id=${encodeURIComponent(activeVenueId)}` : "";
    setWsStatus("connecting");
    Promise.all([
      fetch("/api/v1/health", { headers }).then((r) => {
        if (r.status === 401) {
          sessionStorage.removeItem("cs_token");
          setToken(null);
          return null;
        }
        return r.ok ? r.json() : null;
      }),
      fetch(`/api/v1/analytics/live${qs}`, { headers }).then((r) => (r.ok ? r.json() : null)),
      fetch("/api/v1/venues", { headers }).then((r) => (r.ok ? r.json() : null)),
    ]).then(([h, l, v]) => {
      if (h) setHealth(h);
      if (l) {
        setLive(l);
        setLastLiveAt(new Date().toISOString());
      }
      if (v && v.items) setVenuesList(v.items);
    });

    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let attempt = 0;
    let cancelled = false;
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const wsUrl = `${proto}://${window.location.host}/ws/live?token=${encodeURIComponent(token)}${activeVenueId ? `&venue_id=${encodeURIComponent(activeVenueId)}` : ""}`;

    const connectWs = () => {
      if (cancelled) return;
      setWsStatus(attempt > 0 ? "connecting" : "connecting");
      ws = new WebSocket(wsUrl);
      ws.onopen = () => {
        attempt = 0;
        setWsStatus("live");
      };
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          if (msg.type === "telemetry.update" && msg.payload) {
            setLive(msg.payload);
            setLastLiveAt(new Date().toISOString());
            setWsStatus("live");
          }
        } catch {
          // ignore malformed frames
        }
      };
      ws.onerror = () => setWsStatus("offline");
      ws.onclose = () => {
        setWsStatus("offline");
        if (!cancelled) {
          const delayMs = Math.min(15000, 1000 * Math.pow(2, Math.min(attempt, 4)));
          attempt += 1;
          reconnectTimer = window.setTimeout(connectWs, delayMs);
        }
      };
    };

    connectWs();
    return () => {
      cancelled = true;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      if (ws) ws.close();
    };
  }, [token, activeVenueId]);

  async function handleSetup(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const res = await fetch("/api/v1/auth/setup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password, venue_name: venueName }),
    });
    const data = await res.json();
    if (!res.ok) {
      setError(data.detail || "Setup failed");
      return;
    }
    sessionStorage.setItem("cs_token", data.access_token);
    setToken(data.access_token);
    setAuthStatus({ initialized: true, totp_required: false });
  }

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const res = await fetch("/api/v1/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username,
        password,
        totp_code: totpCode.trim() ? totpCode.trim() : null,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      setError(data.detail || "Login failed");
      return;
    }
    sessionStorage.setItem("cs_token", data.access_token);
    setToken(data.access_token);
  }

  async function handleRegister(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!acceptTerms) {
      setError("You must accept the Terms and Conditions to create an account.");
      return;
    }
    const res = await fetch("/api/v1/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        full_name: fullName.trim(),
        email: email.trim(),
        username: username.trim(),
        password,
        accept_terms: acceptTerms,
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const msg = Array.isArray(data.detail)
        ? data.detail[0]?.msg || "Invalid registration details"
        : data.detail || "Account creation failed";
      setError(msg);
      return;
    }
    sessionStorage.setItem("cs_token", data.access_token);
    setToken(data.access_token);
  }

  async function handleLogout() {
    if (token) {
      await fetch("/api/v1/auth/logout", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      }).catch(() => {});
    }
    sessionStorage.removeItem("cs_token");
    setToken(null);
    setHealth(null);
    setLoginOpen(false);
    setAuthMode("login");
  }

  if (!authStatus) {
    return (
      <div className="min-h-screen flex items-center justify-center cs-bg-dark text-slate-300">
        {error ? (
          <div className="flex items-center gap-2 text-rose-400">
            <AlertTriangle className="w-5 h-5" />
            <span>{error}</span>
          </div>
        ) : (
          <span>Connecting to AI-Powered Crowd Monitoring System...</span>
        )}
      </div>
    );
  }

  if (!token) {
    const isSetup = !authStatus.initialized;
    const openLoginModal = () => {
      setAuthMode("login");
      setError(null);
      setLoginOpen(true);
    };
    const openRegisterModal = () => {
      setAuthMode("register");
      setFullName("");
      setEmail("");
      setUsername("");
      setPassword("");
      setAcceptTerms(false);
      setShowTerms(false);
      setError(null);
      setLoginOpen(true);
    };

    return (
      <div className="min-h-screen">
        <LandingPage
          isSetup={isSetup}
          publicHealth={publicHealth}
          onOpenLogin={openLoginModal}
          onOpenRegister={openRegisterModal}
        />

        {/* Sign-In Modal */}
        {loginOpen && (
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Control Room Sign In"
            className="fixed inset-0 z-50 bg-black/45 backdrop-blur-sm flex items-center justify-center p-4"
          >
            <div className="bg-[#FEFDFB] rounded-[24px] border border-[#D1CDC7] w-full max-w-md p-6 sm:p-8 text-left">
              <div className="flex items-center justify-between gap-3 mb-2">
                <div className="flex items-center gap-2.5">
                  <img src="/images/system-emblem.svg" alt="AI-Powered Crowd Monitoring System" className="w-8 h-8 rounded-lg object-cover" />
                  <h2 className="text-2xl font-semibold text-[#000000] tracking-tight">
                    {isSetup ? "Initialize Control Room" : authMode === "register" ? "Create Account" : "Sign In"}
                  </h2>
                </div>
                <button
                  type="button"
                  onClick={() => setLoginOpen(false)}
                  aria-label="Close sign in"
                  className="p-1.5 rounded-full text-[#55534E] hover:text-[#000000] hover:bg-[#F4F3F0]"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
              <p className="text-xs text-[#55534E] mb-5">
                {isSetup
                  ? "Create your administrator account."
                  : authMode === "register"
                  ? "Create your account to access the crowd monitoring and emergency response platform."
                  : "Sign in to access live cameras and ATZRI telemetry."}
              </p>

              {error && (
                <div className="mb-4 rounded-[12px] border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                  {error}
                </div>
              )}

              <form onSubmit={isSetup ? handleSetup : authMode === "register" ? handleRegister : handleLogin} className="space-y-4">
                {isSetup && (
                  <div>
                    <label className="block text-xs font-medium text-[#1B1A18] mb-1">Venue Name</label>
                    <input
                      value={venueName}
                      onChange={(e) => setVenueName(e.target.value)}
                      className="w-full rounded-[12px] border border-[#D1CDC7] bg-white px-3 py-2 text-sm text-[#000000] focus:border-[#000000] focus:outline-none"
                      required
                    />
                  </div>
                )}
                {!isSetup && authMode === "register" && (
                  <>
                    <div>
                      <label className="block text-xs font-medium text-[#1B1A18] mb-1">Full Name</label>
                      <input
                        value={fullName}
                        onChange={(e) => setFullName(e.target.value)}
                        placeholder="Enter your full name"
                        minLength={2}
                        className="w-full rounded-[12px] border border-[#D1CDC7] bg-white px-3 py-2 text-sm text-[#000000] focus:border-[#000000] focus:outline-none"
                        required
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-[#1B1A18] mb-1">Email Address</label>
                      <input
                        type="email"
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        placeholder="you@example.com"
                        className="w-full rounded-[12px] border border-[#D1CDC7] bg-white px-3 py-2 text-sm text-[#000000] focus:border-[#000000] focus:outline-none"
                        required
                      />
                    </div>
                  </>
                )}
                <div>
                  <label className="block text-xs font-medium text-[#1B1A18] mb-1">Username</label>
                  <input
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="Choose a username (min 3 chars)"
                    className="w-full rounded-[12px] border border-[#D1CDC7] bg-white px-3 py-2 text-sm text-[#000000] focus:border-[#000000] focus:outline-none"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#1B1A18] mb-1">
                    Password {isSetup ? "(min 10 chars)" : authMode === "register" ? "(min 6 chars)" : ""}
                  </label>
                  <div className="relative">
                    <input
                      type={showPassword ? "text" : "password"}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Enter password"
                      className="w-full rounded-[12px] border border-[#D1CDC7] bg-white pl-3 pr-10 py-2 text-sm text-[#000000] focus:border-[#000000] focus:outline-none"
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((s) => !s)}
                      aria-label={showPassword ? "Hide password" : "Show password"}
                      className="absolute right-3 top-2.5 text-[#55534E] hover:text-[#000000]"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>
                {!isSetup && authMode === "login" && authStatus.totp_required && (
                  <div>
                    <label className="block text-xs font-medium text-[#1B1A18] mb-1">2FA TOTP Code</label>
                    <input
                      value={totpCode}
                      onChange={(e) => setTotpCode(e.target.value)}
                      placeholder="6-digit code"
                      className="w-full rounded-[12px] border border-[#D1CDC7] bg-white px-3 py-2 text-sm text-[#000000] focus:border-[#000000] focus:outline-none"
                    />
                  </div>
                )}
                {!isSetup && authMode === "register" && (
                  <div className="space-y-2">
                    <label className="flex items-start gap-2.5 text-xs text-[#1B1A18] cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={acceptTerms}
                        onChange={(e) => setAcceptTerms(e.target.checked)}
                        required
                        className="mt-0.5 h-4 w-4 rounded border-[#D1CDC7] accent-[#000000]"
                      />
                      <span>
                        I agree to the{" "}
                        <button
                          type="button"
                          onClick={() => setShowTerms((v) => !v)}
                          className="font-semibold underline text-[#000000] hover:text-[#55534E]"
                        >
                          Terms and Conditions
                        </button>{" "}
                        and Privacy Policy.
                      </span>
                    </label>
                    {showTerms && (
                      <div className="rounded-[12px] border border-[#E5E2DC] bg-[#F8F7F4] p-3 text-[11px] leading-relaxed text-[#55534E]">
                        This platform processes crowd density and zone telemetry anonymously without facial
                        recognition. By creating an account, you confirm authorized operator use of connected
                        camera feeds and alert workflows in compliance with local privacy regulations.
                      </div>
                    )}
                  </div>
                )}
                <button
                  type="submit"
                  className="w-full h-[44px] flex items-center justify-center gap-2 rounded-[12px] bg-[#CBD810] hover:bg-[#EEF773] px-4 text-sm font-semibold text-[#000000] transition-colors"
                >
                  <Lock className="w-4 h-4" />
                  {isSetup ? "Initialize System" : authMode === "register" ? "Create Account" : "Sign In"}
                </button>
              </form>

              {!isSetup && (
                <div className="mt-4 text-center text-xs text-[#55534E]">
                  {authMode === "login" ? (
                    <button
                      type="button"
                      onClick={() => {
                        setAuthMode("register");
                        setFullName("");
                        setEmail("");
                        setUsername("");
                        setPassword("");
                        setAcceptTerms(false);
                        setShowTerms(false);
                        setError(null);
                      }}
                      className="font-semibold text-[#000000] hover:underline"
                    >
                      Don&apos;t have an account? Create one
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => {
                        setAuthMode("login");
                        setError(null);
                      }}
                      className="font-semibold text-[#000000] hover:underline"
                    >
                      Already have an account? Sign in
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    );
  }

  const navItems: Array<{ id: NavTab; label: string; icon: React.ReactNode; badge?: number }> = [
    { id: "overview", label: "Overview", icon: <LayoutDashboard className="w-4 h-4 shrink-0" /> },
    { id: "cameras", label: "Live Monitoring", icon: <img src="/icons/camera.svg" alt="" className="w-4 h-4 shrink-0" /> },
    { id: "groups", label: "Camera Groups", icon: <Building2 className="w-4 h-4 shrink-0" /> },
    { id: "zones", label: "Zones & Counting", icon: <Layers className="w-4 h-4 shrink-0" /> },
    { id: "atzri", label: "ATZRI Risk", icon: <img src="/icons/atzri.svg" alt="" className="w-4 h-4 shrink-0" /> },
    { id: "alerts", label: "Alert Centre", icon: <Bell className="w-4 h-4 shrink-0" />, badge: live?.venue.active_alerts || 0 },
    { id: "incidents", label: "Incidents", icon: <ShieldAlert className="w-4 h-4 shrink-0" /> },
    { id: "playbooks", label: "Playbooks", icon: <BookOpen className="w-4 h-4 shrink-0" /> },
    { id: "responders", label: "Responders", icon: <Users className="w-4 h-4 shrink-0" /> },
    { id: "orgs", label: "Orgs & Venues", icon: <Building2 className="w-4 h-4 shrink-0" /> },
    { id: "analytics", label: "Analytics", icon: <BarChart3 className="w-4 h-4 shrink-0" /> },
    { id: "health", label: "System Health", icon: <Activity className="w-4 h-4 shrink-0" /> },
    { id: "account", label: "Account & Users", icon: <UserCog className="w-4 h-4 shrink-0" /> },
  ];

  const activeLabel = navItems.find((n) => n.id === tab)?.label || "Control Room";

  const dockItems: DockItemData[] = navItems.map((item) => ({
    icon: item.icon,
    label: item.label,
    onClick: () => setTab(item.id),
    active: tab === item.id,
    badge: item.badge,
  }));

  if (window.location.pathname === "/debug") {
    return (
      <Suspense fallback={<div className="min-h-screen bg-[#0f212d] text-slate-300 p-6 text-sm">Loading diagnostics…</div>}>
        <DebugPage token={token} />
      </Suspense>
    );
  }

  return (
    <div className={darkMode ? "relative min-h-screen cs-bg-dark flex overflow-x-hidden" : "relative min-h-screen cs-bg-light flex overflow-x-hidden"}>
      <div
        aria-hidden="true"
        className={`pointer-events-none fixed inset-0 bg-center bg-no-repeat bg-contain ${
          darkMode ? "opacity-[0.09]" : "opacity-[0.05]"
        }`}
        style={{ backgroundImage: "url('/images/system-emblem.svg')" }}
      />
      {darkMode && <div className="pointer-events-none fixed inset-0 cs-grid-mask" />}
      {/* Collapsible Left Sidebar */}
      <aside
        aria-label="Primary navigation"
        className={`${sidebarOpen ? "w-56" : "w-16"} relative z-10 shrink-0 transition-all duration-200 border-r ${
          darkMode ? "border-white/[0.08] bg-[#0c0c0c]/90 backdrop-blur-md" : "border-slate-200 cs-glass-light"
        } flex flex-col justify-between`}
      >
        <div>
          <div className={`h-16 px-3.5 flex items-center gap-3 border-b ${darkMode ? "border-white/[0.08]" : "border-slate-200"}`}>
            <div className="p-1 rounded-xl bg-[#3b82f6]/15 border border-[#3b82f6]/30 shrink-0">
              <img src="/images/system-emblem.svg" alt="AI-Powered Crowd Monitoring System" className="w-8 h-8 rounded-lg object-cover shrink-0" />
            </div>
            {sidebarOpen && (
              <div className="min-w-0">
                <div className="font-bold text-[11px] leading-tight line-clamp-2" title="AI-Powered, Privacy-Preserving Crowd Monitoring, Risk Assessment and Emergency Response Management System">
                  AI-Powered Crowd Monitoring &amp; Response
                </div>
                <div className={`text-[10px] font-mono-data uppercase tracking-wider truncate ${darkMode ? "text-gray-400" : "text-slate-500"}`}>Control Room</div>
              </div>
            )}
          </div>

          <nav className="p-2.5 space-y-1">
            {navItems.map((item) => {
              const active = tab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setTab(item.id)}
                  title={item.label}
                  className={`w-full flex items-center justify-between gap-2.5 rounded-xl px-3 py-2 text-xs font-semibold transition focus:outline-none focus:ring-2 focus:ring-[#3b82f6] ${
                    active
                      ? "cs-cta"
                      : darkMode
                      ? "text-gray-400 hover:bg-white/[0.05] hover:text-white"
                      : "text-slate-700 hover:bg-slate-200/70"
                  }`}
                >
                  <span className="flex items-center gap-2.5 min-w-0">
                    {item.icon}
                    {sidebarOpen && <span className="truncate">{item.label}</span>}
                  </span>
                  {sidebarOpen && item.badge ? (
                    <span className="rounded-full bg-rose-500 text-white px-1.5 py-0.5 text-[10px] font-bold">
                      {item.badge}
                    </span>
                  ) : null}
                </button>
              );
            })}
          </nav>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="relative z-10 flex-1 min-w-0 flex flex-col">
        <header
          className={`h-16 px-3 sm:px-5 border-b ${
            darkMode
              ? "border-white/[0.08] bg-[#0c0c0c]/80 backdrop-blur-md"
              : "border-slate-200 bg-white/80 backdrop-blur-md"
          } flex items-center justify-between gap-2 sticky top-0 z-20`}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              onClick={() => setSidebarOpen((s) => !s)}
              aria-label="Toggle sidebar"
              className={`p-2 rounded-lg border shrink-0 ${darkMode ? "border-white/[0.08] bg-[#111] hover:bg-white/[0.06]" : "border-slate-300 hover:bg-slate-100"}`}
            >
              <Menu className="w-4 h-4" />
            </button>

            <span className="text-sm font-bold truncate">{activeLabel}</span>

            <span className="inline-flex items-center gap-2 rounded-full border border-[#22c55e]/30 bg-[#22c55e]/10 px-2.5 py-1 text-[11px] font-mono-data font-semibold text-[#22c55e] whitespace-nowrap shrink-0">
              <span className="aegis-pulse inline-block" style={{ backgroundColor: "#22c55e", color: "#22c55e" }} />
              {health ? `System ${health.status}` : "Connecting"}
            </span>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
            {venuesList.length > 0 && (
              <select
                aria-label="Active Venue Selector"
                value={activeVenueId}
                onChange={async (e) => {
                  const nextId = e.target.value;
                  if (!nextId) {
                    setActiveVenueId("");
                    return;
                  }
                  const res = await fetch(`/api/v1/venues/${nextId}/switch`, {
                    method: "POST",
                    headers: { Authorization: `Bearer ${token}` },
                  });
                  if (res.ok) setActiveVenueId(nextId);
                }}
                className={`rounded-lg border px-2 py-1 text-xs ${darkMode ? "border-slate-800 bg-slate-900 text-slate-200" : "border-slate-300 bg-white text-slate-800"}`}
              >
                <option value="">All Authorized Venues</option>
                {venuesList.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
              </select>
            )}
            <span className="hidden lg:inline text-xs font-mono-data text-gray-400 px-2 whitespace-nowrap">{clock}</span>

            <button
              onClick={() => setTab("alerts")}
              aria-label="Alert Centre"
              title="Alert Centre"
              className={`relative p-2 rounded-lg border shrink-0 ${darkMode ? "border-slate-800 hover:bg-slate-800" : "border-slate-300 hover:bg-slate-100"}`}
            >
              <Bell className="w-4 h-4" />
              {(live?.venue.active_alerts ?? 0) > 0 && (
                <span className="absolute -top-1 -right-1 rounded-full bg-rose-500 text-white text-[9px] px-1.5 font-bold">
                  {live?.venue.active_alerts}
                </span>
              )}
            </button>

            <button
              onClick={toggleFullscreen}
              aria-label={isFullscreen ? "Exit fullscreen" : "Enter fullscreen"}
              title={isFullscreen ? "Exit fullscreen" : "Fullscreen"}
              className={`p-2 rounded-lg border shrink-0 ${darkMode ? "border-slate-800 hover:bg-slate-800" : "border-slate-300 hover:bg-slate-100"}`}
            >
              {isFullscreen ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
            </button>

            <button
              onClick={() => setDarkMode((d) => !d)}
              aria-label="Toggle theme"
              title={darkMode ? "Switch to Light Mode" : "Switch to Dark Mode"}
              className={`p-2 rounded-lg border shrink-0 ${darkMode ? "border-slate-800 hover:bg-slate-800" : "border-slate-300 hover:bg-slate-100"}`}
            >
              {darkMode ? <Sun className="w-4 h-4 text-amber-300" /> : <Moon className="w-4 h-4 text-slate-700" />}
            </button>

            <button
              onClick={handleLogout}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 sm:px-3 py-1.5 text-xs whitespace-nowrap shrink-0 ${
                darkMode ? "border-slate-800 text-slate-300 hover:bg-slate-800" : "border-slate-300 text-slate-700 hover:bg-slate-100"
              }`}
            >
              <LogOut className="w-3.5 h-3.5 shrink-0" />
              <span className="hidden sm:inline">Sign Out</span>
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 md:p-6 pb-24 max-w-7xl w-full mx-auto space-y-6">
          <Suspense fallback={<div className="p-6 text-sm text-slate-400">Loading module…</div>}>
          {tab === "overview" ? (
            <OverviewPanel
              key={`ov-${activeVenueId}`}
              token={token}
              live={live}
              darkMode={darkMode}
              wsStatus={wsStatus}
              lastLiveAt={lastLiveAt}
              activeVenueId={activeVenueId}
              onRefreshLive={refreshLiveTelemetry}
              onNavigate={(next) => setTab(next)}
            />
          ) : tab === "cameras" ? (
            <CameraWall key={`cam-${activeVenueId}`} token={token} activeVenueId={activeVenueId} />
          ) : tab === "groups" ? (
            <GroupsPanel key={`grp-${activeVenueId}`} token={token} activeVenueId={activeVenueId} selectedGroupId={selectedGroupId} onSelectGroup={setSelectedGroupId} />
          ) : tab === "zones" ? (
            <ZonesPanel key={`zon-${activeVenueId}`} token={token} activeVenueId={activeVenueId} live={live} />
          ) : tab === "atzri" ? (
            <ATZRIPanel key={`atz-${activeVenueId}`} live={live} token={token} activeVenueId={activeVenueId} />
          ) : tab === "alerts" ? (
            <AlertsPanel key={`alt-${activeVenueId}`} token={token} activeVenueId={activeVenueId} />
          ) : tab === "incidents" ? (
            <IncidentsPanel key={`inc-${activeVenueId}`} token={token} activeVenueId={activeVenueId} />
          ) : tab === "playbooks" ? (
            <PlaybooksPanel key={`pbk-${activeVenueId}`} token={token} activeVenueId={activeVenueId} />
          ) : tab === "responders" ? (
            <RespondersPanel key={`rsp-${activeVenueId}`} token={token} activeVenueId={activeVenueId} />
          ) : tab === "orgs" ? (
            <OrgsVenuesPanel
              token={token}
              activeVenueId={activeVenueId}
              onVenuesUpdated={() => {
                fetch("/api/v1/venues", { headers: { Authorization: `Bearer ${token}` } })
                  .then((r) => (r.ok ? r.json() : null))
                  .then((v) => v?.items && setVenuesList(v.items));
              }}
            />
          ) : tab === "account" ? (
            <AccountPanel token={token} />
          ) : tab === "health" ? (
            <SystemHealthPanel token={token} />
          ) : (
            <AnalyticsPanel key={`ana-${activeVenueId}`} token={token} activeVenueId={activeVenueId} />
          )}
          </Suspense>
        </main>
      </div>

      {/* Floating macOS-style Magnification Dock */}
      <div className="fixed bottom-3 left-1/2 -translate-x-1/2 z-30 pointer-events-none max-w-[95vw]">
        <MagnificationDock
          items={dockItems}
          darkMode={darkMode}
          panelHeight={58}
          baseItemSize={42}
          magnification={62}
          distance={160}
        />
      </div>
    </div>
  );
}
