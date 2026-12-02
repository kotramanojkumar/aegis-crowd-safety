import { useEffect, useState } from "react";
import { Shield, Activity, LogOut, Lock, CheckCircle2, AlertTriangle, Camera as CameraIcon, Layers, Bell, ShieldAlert, Users, BarChart3, Sun, Moon, Languages } from "lucide-react";
import { CameraWall } from "./CameraWall";
import { ZonesPanel, type LiveTelemetry } from "./ZonesPanel";
import { AlertsPanel } from "./AlertsPanel";
import { IncidentsPanel } from "./IncidentsPanel";
import { PhoneConnect } from "./PhoneConnect";
import { RespondersPanel } from "./RespondersPanel";
import { ResponderPage } from "./ResponderPage";
import { AnalyticsPanel } from "./AnalyticsPanel";
import { DebugPage } from "./DebugPage";

interface AuthStatus {
  initialized: boolean;
  totp_required: boolean;
}

interface HealthData {
  status: string;
  uptime_seconds: number;
  cpu_percent: number;
  memory_percent: number;
  cameras: { total: number; online: number; degraded: number; offline: number };
}

interface AuditEntry {
  id: number;
  actor: string;
  action: string;
  target_type: string;
  created_at: string;
}

export default function App() {
  if (window.location.pathname === "/debug") {
    return <DebugPage />;
  }
  if (window.location.pathname === "/connect") {
    return <PhoneConnect />;
  }
  if (window.location.pathname.startsWith("/respond/")) {
    const respToken = window.location.pathname.replace("/respond/", "");
    return <ResponderPage token={respToken} />;
  }
  const [authStatus, setAuthStatus] = useState<AuthStatus | null>(null);
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem("cs_token"));
  const [username, setUsername] = useState("operator");
  const [password, setPassword] = useState("");
  const [venueName, setVenueName] = useState("Central Station Concourse");
  const [totpCode, setTotpCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [health, setHealth] = useState<HealthData | null>(null);
  const [audit, setAudit] = useState<AuditEntry[]>([]);
  const [live, setLive] = useState<LiveTelemetry | null>(null);
  const [tab, setTab] = useState<"overview" | "cameras" | "zones" | "alerts" | "incidents" | "responders" | "analytics">("cameras");
  const [darkMode, setDarkMode] = useState(true);
  const [lang, setLang] = useState<"en" | "hi">("en");

  const t = (en: string, hi: string) => (lang === "hi" ? hi : en);

  useEffect(() => {
    fetch("/api/v1/auth/status")
      .then((r) => r.json())
      .then((data: AuthStatus) => setAuthStatus(data))
      .catch(() => setError("Unable to reach CrowdSafety backend"));
  }, []);

  useEffect(() => {
    if (!token) return;
    const headers = { Authorization: `Bearer ${token}` };
    Promise.all([
      fetch("/api/v1/health", { headers }).then((r) => (r.ok ? r.json() : null)),
      fetch("/api/v1/audit?limit=10", { headers }).then((r) => (r.ok ? r.json() : null)),
      fetch("/api/v1/analytics/live", { headers }).then((r) => (r.ok ? r.json() : null)),
    ]).then(([h, a, l]) => {
      if (h) setHealth(h);
      if (a?.items) setAudit(a.items);
      if (l) setLive(l);
    });

    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${window.location.host}/ws/live?token=${encodeURIComponent(token)}`);
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.type === "telemetry.update" && msg.payload) setLive(msg.payload);
      } catch {
        // ignore malformed frames
      }
    };
    return () => ws.close();
  }, [token]);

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
  }

  if (!authStatus) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-300">
        {error ? (
          <div className="flex items-center gap-2 text-rose-400">
            <AlertTriangle className="w-5 h-5" />
            <span>{error}</span>
          </div>
        ) : (
          <span>Connecting to CrowdSafety...</span>
        )}
      </div>
    );
  }

  if (!token) {
    const isSetup = !authStatus.initialized;
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950 p-4">
        <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900/90 p-8 shadow-2xl">
          <div className="flex items-center gap-3 mb-6">
            <div className="p-2.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-400">
              <Shield className="w-6 h-6" />
            </div>
            <div>
              <h1 className="text-xl font-semibold text-white">CrowdSafety</h1>
              <p className="text-xs text-slate-400">
                {isSetup ? "First-run administrator setup" : "Control Room Sign In"}
              </p>
            </div>
          </div>

          {error && (
            <div className="mb-4 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-300">
              {error}
            </div>
          )}

          <form onSubmit={isSetup ? handleSetup : handleLogin} className="space-y-4">
            {isSetup && (
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Venue Name</label>
                <input
                  value={venueName}
                  onChange={(e) => setVenueName(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
                  required
                />
              </div>
            )}
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Administrator Username</label>
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
                required
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">
                Password {isSetup && "(min 10 chars)"}
              </label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
                required
              />
            </div>
            {!isSetup && authStatus.totp_required && (
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">2FA TOTP Code</label>
                <input
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value)}
                  placeholder="6-digit code"
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
                />
              </div>
            )}
            <button
              type="submit"
              className="w-full flex items-center justify-center gap-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-4 py-2.5 text-sm font-medium text-white transition"
            >
              <Lock className="w-4 h-4" />
              {isSetup ? "Initialize CrowdSafety" : "Sign In"}
            </button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className={darkMode ? "min-h-screen bg-slate-950 text-slate-100" : "min-h-screen bg-slate-100 text-slate-900"}>
      <header className={darkMode ? "border-b border-slate-800 bg-slate-900/70 px-6 py-4 flex items-center justify-between" : "border-b border-slate-300 bg-white px-6 py-4 flex items-center justify-between"}>
        <div className="flex items-center gap-3">
          <Shield className="w-6 h-6 text-emerald-400" />
          <span className="font-semibold text-lg">CrowdSafety Control Room</span>
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 border border-emerald-500/30 px-2.5 py-0.5 text-xs text-emerald-300">
            <CheckCircle2 className="w-3.5 h-3.5" />
            {health ? `System ${health.status}` : "Loading"}
          </span>
          <nav className="ml-4 flex items-center gap-1">
            <button
              onClick={() => setTab("cameras")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${tab === "cameras" ? "bg-emerald-600 text-white" : "text-slate-300 hover:bg-slate-800"}`}
            >
              <CameraIcon className="w-3.5 h-3.5" /> Camera Wall
            </button>
            <button
              onClick={() => setTab("zones")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${tab === "zones" ? "bg-emerald-600 text-white" : "text-slate-300 hover:bg-slate-800"}`}
            >
              <Layers className="w-3.5 h-3.5" /> Zones & Counting
            </button>
            <button
              onClick={() => setTab("alerts")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${tab === "alerts" ? "bg-emerald-600 text-white" : "text-slate-300 hover:bg-slate-800"}`}
            >
              <Bell className="w-3.5 h-3.5" /> Rules & Alerts {live?.venue.active_alerts ? `(${live.venue.active_alerts})` : ""}
            </button>
            <button
              onClick={() => setTab("incidents")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${tab === "incidents" ? "bg-emerald-600 text-white" : "text-slate-300 hover:bg-slate-800"}`}
            >
              <ShieldAlert className="w-3.5 h-3.5" /> Incidents
            </button>
            <button
              onClick={() => setTab("responders")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${tab === "responders" ? "bg-emerald-600 text-white" : "text-slate-300 hover:bg-slate-800"}`}
            >
              <Users className="w-3.5 h-3.5" /> {t("Responders", "रिस्पॉन्डर")}
            </button>
            <button
              onClick={() => setTab("analytics")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${tab === "analytics" ? "bg-emerald-600 text-white" : "text-slate-300 hover:bg-slate-800"}`}
            >
              <BarChart3 className="w-3.5 h-3.5" /> {t("Analytics", "विश्लेषण")}
            </button>
            <button
              onClick={() => setTab("overview")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${tab === "overview" ? "bg-emerald-600 text-white" : "text-slate-300 hover:bg-slate-800"}`}
            >
              <Activity className="w-3.5 h-3.5" /> {t("System & Audit", "सिस्टम")}
            </button>
          </nav>
        </div>
        <div className="flex items-center gap-2">
          <a
            href="/debug"
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-emerald-300 hover:bg-slate-800"
          >
            /debug
          </a>
          <button
            onClick={() => setLang((l) => (l === "en" ? "hi" : "en"))}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
          >
            <Languages className="w-3.5 h-3.5" /> {lang === "en" ? "EN / हिं" : "हिं / EN"}
          </button>
          <button
            onClick={() => setDarkMode((d) => !d)}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
            title="Toggle Dark Mode"
          >
            {darkMode ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
          </button>
          <button
            onClick={handleLogout}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
          >
            <LogOut className="w-3.5 h-3.5" />
            {t("Sign Out", "लॉग आउट")}
          </button>
        </div>
      </header>

      <main className="max-w-6xl mx-auto p-6 space-y-6">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3">
            <div className="text-[11px] text-slate-400">Venue Occupancy</div>
            <div className="text-xl font-semibold text-white">{live?.venue.total_occupancy ?? 0}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3">
            <div className="text-[11px] text-slate-400">Entries (IN)</div>
            <div className="text-xl font-semibold text-emerald-400">{live?.venue.total_entries ?? 0}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3">
            <div className="text-[11px] text-slate-400">Exits (OUT)</div>
            <div className="text-xl font-semibold text-amber-400">{live?.venue.total_exits ?? 0}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3">
            <div className="text-[11px] text-slate-400">Cameras Online</div>
            <div className="text-xl font-semibold text-white">{live ? `${live.venue.cameras_online}/${live.venue.cameras_total}` : "0/0"}</div>
          </div>
        </div>

        {tab === "cameras" ? (
          <CameraWall token={token} />
        ) : tab === "zones" ? (
          <ZonesPanel token={token} live={live} />
        ) : tab === "alerts" ? (
          <AlertsPanel token={token} />
        ) : tab === "incidents" ? (
          <IncidentsPanel token={token} />
        ) : tab === "responders" ? (
          <RespondersPanel token={token} />
        ) : tab === "analytics" ? (
          <AnalyticsPanel token={token} />
        ) : (
          <>
            <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="flex items-center gap-2 text-xs text-slate-400 mb-2">
              <Activity className="w-4 h-4 text-emerald-400" />
              CPU / Memory
            </div>
            <div className="text-2xl font-semibold">
              {health ? `${health.cpu_percent.toFixed(1)}% / ${health.memory_percent.toFixed(1)}%` : "—"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="text-xs text-slate-400 mb-2">Cameras Online</div>
            <div className="text-2xl font-semibold">
              {health ? `${health.cameras.online} / ${health.cameras.total}` : "—"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="text-xs text-slate-400 mb-2">Backend Uptime</div>
            <div className="text-2xl font-semibold">
              {health ? `${Math.round(health.uptime_seconds)}s` : "—"}
            </div>
          </div>
        </section>

        <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <h2 className="text-sm font-semibold text-slate-200 mb-3">Recent Audit Log</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-300">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-4">Actor</th>
                  <th className="py-2 pr-4">Action</th>
                  <th className="py-2 pr-4">Target</th>
                  <th className="py-2">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {audit.map((entry) => (
                  <tr key={entry.id}>
                    <td className="py-2 pr-4 font-medium text-white">{entry.actor}</td>
                    <td className="py-2 pr-4 text-emerald-300">{entry.action}</td>
                    <td className="py-2 pr-4">{entry.target_type}</td>
                    <td className="py-2 text-slate-400">{entry.created_at}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
          </>
        )}
      </main>
    </div>
  );
}
