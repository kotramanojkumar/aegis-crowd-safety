import { useEffect, useState } from "react";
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
} from "lucide-react";
import { CameraWall } from "./CameraWall";
import { ZonesPanel, type LiveTelemetry } from "./ZonesPanel";
import { AlertsPanel } from "./AlertsPanel";
import { PhoneConnect } from "./PhoneConnect";
import { ResponderPage } from "./ResponderPage";
import { AnalyticsPanel } from "./AnalyticsPanel";
import { DebugPage } from "./DebugPage";
import { ATZRIPanel } from "./ATZRIPanel";
import { OverviewPanel } from "./OverviewPanel";
import { MagnificationDock, type DockItemData } from "./components/MagnificationDock";
import CardSwap, { Card } from "./components/CardSwap";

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
  | "zones"
  | "atzri"
  | "alerts"
  | "analytics";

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
  const [publicHealth, setPublicHealth] = useState<PublicHealth | null>(null);
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem("cs_token"));
  const [username, setUsername] = useState("operator");
  const [password, setPassword] = useState("");
  const [venueName, setVenueName] = useState("Central Station Concourse");
  const [totpCode, setTotpCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [health, setHealth] = useState<HealthData | null>(null);
  const [live, setLive] = useState<LiveTelemetry | null>(null);

  const initialTab = (new URLSearchParams(window.location.search).get("tab") || "overview") as NavTab;
  const [tab, setTab] = useState<NavTab>(initialTab);
  const [darkMode, setDarkMode] = useState(true);
  const [sidebarOpen, setSidebarOpen] = useState(() =>
    typeof window !== "undefined" ? window.innerWidth >= 1024 : true
  );
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [loginOpen, setLoginOpen] = useState(false);
  const [activeChip, setActiveChip] = useState<"zones" | "sources" | "privacy">("zones");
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
      .catch(() => setError("Unable to reach CrowdGuard backend"));
    fetch("/healthz")
      .then((r) => (r.ok ? r.json() : null))
      .then((data: PublicHealth | null) => {
        if (data) setPublicHealth(data);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!token) return;
    const headers = { Authorization: `Bearer ${token}` };
    Promise.all([
      fetch("/api/v1/health", { headers }).then((r) => {
        if (r.status === 401) {
          sessionStorage.removeItem("cs_token");
          setToken(null);
          return null;
        }
        return r.ok ? r.json() : null;
      }),
      fetch("/api/v1/analytics/live", { headers }).then((r) => (r.ok ? r.json() : null)),
    ]).then(([h, l]) => {
      if (h) setHealth(h);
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
      <div className="min-h-screen flex items-center justify-center cs-bg-dark text-slate-300">
        {error ? (
          <div className="flex items-center gap-2 text-rose-400">
            <AlertTriangle className="w-5 h-5" />
            <span>{error}</span>
          </div>
        ) : (
          <span>Connecting to CrowdGuard AI...</span>
        )}
      </div>
    );
  }

  if (!token) {
    const isSetup = !authStatus.initialized;
    const chipContent = {
      zones: {
        eyebrow: "ZONES & TRIPWIRES",
        titleA: "Count every crossing, ",
        titleB: "never a face.",
        body: "Draw polygon restricted zones and directional IN/OUT tripwire lines per camera. Measure occupancy and flow with zero biometric identity storage.",
      },
      sources: {
        eyebrow: "MULTI-SOURCE INGESTION",
        titleA: "Any camera feed, ",
        titleB: "one control room.",
        body: "Connect USB webcams (DirectShow/MSMF), upload .mp4/.avi/.mov/.mkv/.webm files, stream RTSP/HTTP IP cameras, or pair a phone over HTTPS/WSS QR.",
      },
      privacy: {
        eyebrow: "LOCAL-FIRST PRIVACY",
        titleA: "Edge inference, ",
        titleB: "zero cloud lock-in.",
        body: "YOLOv8 person detection and ByteTrack multi-object tracking run locally on your machine with optional face blur and SQLite persistence.",
      },
    }[activeChip];

    return (
      <div className="min-h-screen clay-body">
        {/* Full-Bleed Claymation Hero Diorama */}
        <section className="relative min-h-[540px] sm:min-h-[620px] flex flex-col justify-between overflow-hidden">
          <img
            src="/images/clay-zones.jpg"
            alt="CrowdGuard AI 3D claymation concourse with tripwire counting arch"
            className="absolute inset-0 w-full h-full object-cover"
          />
          <div
            aria-hidden="true"
            className="absolute inset-0"
            style={{
              background: "linear-gradient(rgba(0,0,0,0.18) 0%, rgba(0,0,0,0.62) 78%, rgba(0,0,0,0.72) 100%)",
            }}
          />

          {/* Transparent 59px Top Bar (minimal: brand + Enter Control Room only) */}
          <header className="relative z-10 h-[59px] max-w-[1280px] w-full mx-auto px-4 sm:px-8 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-full bg-[#FEFDFB] flex items-center justify-center p-1">
                <img src="/icons/shield.svg" alt="CrowdGuard AI" className="w-5 h-5" />
              </div>
              <span className="font-bold text-[15px] text-white tracking-tight">CrowdGuard AI</span>
            </div>

            <button
              type="button"
              onClick={() => setLoginOpen(true)}
              className="h-[39px] px-4 rounded-[12px] bg-[#000000] hover:bg-[#282C35] text-white text-[13px] font-medium transition-colors"
            >
              {isSetup ? "Initialize" : "Enter Control Room"}
            </button>
          </header>

          {/* Lower-Third Hero Headline & Lime CTA Cluster */}
          <div className="relative z-10 max-w-[1280px] w-full mx-auto px-4 sm:px-8 pt-16 pb-20">
            <div className="max-w-3xl space-y-5">
              <h1 className="clay-display-hero text-[44px] sm:text-[64px] lg:text-[84px] font-semibold text-white">
                Crowd safety, sculpted for privacy.
              </h1>
              <p className="text-[16px] sm:text-[18px] text-white/85 max-w-xl leading-relaxed">
                Real-time multi-camera occupancy, tripwire IN/OUT counting, and ATZRI surge intelligence running locally with zero facial recognition.
              </p>
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <button
                  type="button"
                  onClick={() => setLoginOpen(true)}
                  className="h-[47px] px-[18px] rounded-[16px] bg-[#CBD810] hover:bg-[#EEF773] text-black text-[15px] font-semibold transition-colors"
                >
                  {isSetup ? "Initialize Control Room" : "Enter Control Room"}
                </button>
              </div>
            </div>
          </div>

          <div
            aria-hidden="true"
            className="relative z-10 h-6 w-full"
            style={{ background: "linear-gradient(rgba(254,253,251,0), rgb(254,253,251))" }}
          />
        </section>

        {/* Overlapping Cream Status & Proof Band */}
        <section className="max-w-[1280px] mx-auto px-4 sm:px-8 -mt-6 relative z-20">
          <div className="bg-[#FEFDFB] rounded-[24px] border border-[#D1CDC7]/70 p-6 sm:p-8">
            <p className="text-center text-[14px] font-medium text-[#55534E] mb-6">
              Live local-first system telemetry from <span className="font-mono text-[#1B1A18]">/healthz</span>
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="clay-mini-tile">
                <div className="text-[12px] font-semibold uppercase tracking-wider text-[#79756D]">Backend Service</div>
                <div className="text-[28px] font-semibold text-[#000000] mt-1">
                  {publicHealth ? (publicHealth.status === "ok" ? "Online" : publicHealth.status) : "Checking"}
                </div>
                <div className="text-[13px] text-[#55534E] mt-0.5">{publicHealth?.service || "crowdsafety-backend"}</div>
              </div>
              <div className="clay-mini-tile">
                <div className="text-[12px] font-semibold uppercase tracking-wider text-[#79756D]">Risk Engine</div>
                <div className="text-[28px] font-semibold text-[#000000] mt-1">ATZRI</div>
                <div className="text-[13px] text-[#55534E] mt-0.5">Adaptive Temporal Zone Risk Index</div>
              </div>
              <div className="clay-mini-tile">
                <div className="text-[12px] font-semibold uppercase tracking-wider text-[#79756D]">Local Storage</div>
                <div className="text-[28px] font-semibold text-[#000000] mt-1">SQLite</div>
                <div className="text-[13px] text-[#55534E] mt-0.5">db: {publicHealth?.db || "checking"} · Zero cloud</div>
              </div>
            </div>
          </div>
        </section>

        {/* Filter-Chip Rail + Pastel Blue Feature Band */}
        <section className="max-w-[1280px] mx-auto px-4 sm:px-8 pt-16">
          <div className="flex flex-wrap items-center justify-center gap-2.5 mb-8">
            {(
              [
                { id: "zones", label: "Zones & Tripwires" },
                { id: "sources", label: "Multi-Source Wall" },
                { id: "privacy", label: "Anonymous Tracking" },
              ] as const
            ).map((chip) => (
              <button
                key={chip.id}
                type="button"
                onClick={() => setActiveChip(chip.id)}
                className={`h-[44px] px-4 rounded-[12px] text-[14px] font-medium transition-colors ${
                  activeChip === chip.id
                    ? "bg-[#EEF773] text-[#1B1A18]"
                    : "bg-[#F4F3F0] text-[#55534E] hover:text-[#000000]"
                }`}
              >
                {chip.label}
              </button>
            ))}
          </div>

          <div className="clay-panel-blue p-6 sm:p-10 grid grid-cols-1 lg:grid-cols-2 gap-8 items-center">
            <div className="space-y-5 max-w-[479px]">
              <span className="inline-block rounded-full bg-[#1B1A18] text-[#FEFDFB] px-3 py-1 text-[11px] font-semibold uppercase tracking-wider">
                {chipContent.eyebrow}
              </span>
              <h2 className="clay-display-md text-[40px] sm:text-[56px] font-medium text-[#000000]">
                {chipContent.titleA}
                <span className="text-[#2563eb]">{chipContent.titleB}</span>
              </h2>
              <p className="text-[16px] leading-[1.5] text-[#55534E]">{chipContent.body}</p>
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <button
                  type="button"
                  onClick={() => setLoginOpen(true)}
                  className="h-[44px] px-4 rounded-[12px] bg-[#EEF773] hover:bg-[#CBD810] text-[#1B1A18] text-[14px] font-semibold transition-colors"
                >
                  Open Live Wall
                </button>
              </div>
            </div>

            <div className="overflow-hidden rounded-[24px]">
              <img
                src="/images/clay-zones.jpg"
                alt="3D claymation illustration of CrowdGuard AI tripwire arch and anonymous pedestrian flow"
                className="w-full h-auto block object-cover"
              />
            </div>
          </div>
        </section>

        {/* Pastel Coral Feature Band: ATZRI Predictive Risk */}
        <section className="max-w-[1280px] mx-auto px-4 sm:px-8 pt-16">
          <div className="clay-panel-coral p-6 sm:p-10 grid grid-cols-1 lg:grid-cols-2 gap-8 items-center">
            <div className="overflow-hidden rounded-[24px] order-2 lg:order-1">
              <img
                src="/images/clay-atzri.jpg"
                alt="3D claymation illustration of CrowdGuard AI safety shield and ATZRI risk gauge"
                className="w-full h-auto block object-cover"
              />
            </div>

            <div className="space-y-5 max-w-[479px] order-1 lg:order-2">
              <span className="inline-block rounded-full bg-[#c2410c] text-white px-3 py-1 text-[11px] font-semibold uppercase tracking-wider">
                PREDICTIVE SAFETY
              </span>
              <h2 className="clay-display-md text-[40px] sm:text-[56px] font-medium text-[#000000]">
                Spot crowd surges <span className="text-[#c2410c]">before they peak.</span>
              </h2>
              <p className="text-[16px] leading-[1.5] text-[#55534E]">
                ATZRI combines density, speed, dwell time, and hysteresis per zone—triggering threshold alerts, WebAudio chimes, and ring-buffered snapshots automatically.
              </p>
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <button
                  type="button"
                  onClick={() => setLoginOpen(true)}
                  className="h-[40px] px-4 rounded-[12px] bg-[#1B1A18] hover:bg-[#282C35] text-[#FEFDFB] text-[14px] font-medium transition-colors"
                >
                  Inspect ATZRI
                </button>
              </div>
            </div>
          </div>
        </section>

        {/* Real Control Room & Module Photo CardSwap Showcase (#F4F3F0 Band) */}
        <section className="max-w-[1280px] mx-auto px-4 sm:px-8 pt-16 pb-16">
          <div className="bg-[#F4F3F0] rounded-[24px] p-6 sm:p-12 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center overflow-hidden">
            <div className="lg:col-span-5 space-y-5">
              <span className="inline-block rounded-full bg-[#1B1A18] text-[#FEFDFB] px-3 py-1 text-[11px] font-semibold uppercase tracking-wider">
                MODULES IN MOTION
              </span>
              <h2 className="clay-display-md text-[36px] sm:text-[48px] font-medium text-[#000000]">
                Inside the Control Room
              </h2>
              <p className="text-[16px] text-[#55534E] leading-relaxed">
                Explore every CrowdGuard AI module—from live multi-camera monitoring and anonymous person detection to zone counting, ATZRI risk, alerts, and analytics. Hover to pause any card.
              </p>
              <div className="flex flex-wrap gap-2 pt-1">
                {[
                  "Live Monitoring",
                  "Person Detection",
                  "Zone Counting",
                  "ATZRI Risk",
                  "Alert Centre",
                  "Analytics",
                ].map((tag) => (
                  <span
                    key={tag}
                    className="rounded-full bg-[#FEFDFB] border border-[#D1CDC7] px-3 py-1 text-xs font-medium text-[#1B1A18]"
                  >
                    {tag}
                  </span>
                ))}
              </div>
              <div className="pt-2">
                <button
                  type="button"
                  onClick={() => setLoginOpen(true)}
                  className="h-[44px] px-5 rounded-[12px] bg-[#EEF773] hover:bg-[#CBD810] text-[#1B1A18] text-[14px] font-semibold transition-colors"
                >
                  Launch Control Room
                </button>
              </div>
            </div>

            <div className="lg:col-span-7 flex items-center justify-center py-10 sm:py-14">
              <CardSwap
                width={380}
                height={270}
                cardDistance={34}
                verticalDistance={36}
                delay={3800}
                pauseOnHover={true}
                skewAmount={4}
                onCardClick={() => setLoginOpen(true)}
              >
                {[
                  {
                    title: "Live Monitoring",
                    desc: "USB webcams, video files, RTSP/HTTP & HTTPS phone QR feeds.",
                    image: "/images/clay-live.jpg",
                  },
                  {
                    title: "Person Detection",
                    desc: "Anonymous YOLOv8 + ByteTrack tracking with zero face ID.",
                    image: "/images/clay-zones.jpg",
                  },
                  {
                    title: "Zone Counting",
                    desc: "Polygon restricted zones & directional IN/OUT tripwires.",
                    image: "/images/control-room-overview.png",
                  },
                  {
                    title: "ATZRI Risk",
                    desc: "Adaptive Temporal Zone Risk Index for surge prediction.",
                    image: "/images/clay-atzri.jpg",
                  },
                  {
                    title: "Alert Centre",
                    desc: "Overcrowding threshold alerts, chime & snapshot ring buffer.",
                    image: "/images/aegis-dashboard.png",
                  },
                  {
                    title: "Analytics",
                    desc: "Live occupancy trends, safety index & /debug diagnostics.",
                    image: "/images/control-room-overview.png",
                  },
                ].map((slide) => (
                  <Card key={slide.title} className="overflow-hidden cursor-pointer group">
                    <div className="relative h-full w-full">
                      <img
                        src={slide.image}
                        alt={slide.title}
                        className="w-full h-full object-cover transition-transform duration-700 group-hover:scale-105"
                      />
                      <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/25 to-transparent" />
                      <div className="absolute bottom-0 left-0 right-0 p-5 text-white">
                        <div className="text-base font-semibold tracking-tight">{slide.title}</div>
                        <p className="text-xs text-white/80 mt-0.5 leading-relaxed">{slide.desc}</p>
                      </div>
                    </div>
                  </Card>
                ))}
              </CardSwap>
            </div>
          </div>
        </section>

        {/* Footer */}
        <footer className="border-t border-[#D1CDC7] bg-[#FEFDFB] py-10 px-4 sm:px-8">
          <div className="max-w-[1280px] mx-auto flex flex-col sm:flex-row sm:items-center justify-between gap-4 text-[13px] text-[#55534E]">
            <div>
              <span className="font-semibold text-[#000000]">CrowdGuard AI</span> · Privacy-Aware Predictive Crowd Safety &amp; Restricted-Zone Intelligence
            </div>
            <div className="flex items-center gap-4">
              <button type="button" onClick={() => setLoginOpen(true)} className="text-[#000000] font-medium hover:underline">
                Control Room Sign In
              </button>
            </div>
          </div>
        </footer>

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
                  <img src="/icons/shield.svg" alt="CrowdGuard AI" className="w-6 h-6" />
                  <h2 className="text-2xl font-semibold text-[#000000] tracking-tight">
                    {isSetup ? "Initialize Control Room" : "Sign In"}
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
                {isSetup ? "Create your single-administrator account." : "Sign in to access live cameras and ATZRI telemetry."}
              </p>

              {error && (
                <div className="mb-4 rounded-[12px] border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                  {error}
                </div>
              )}

              <form onSubmit={isSetup ? handleSetup : handleLogin} className="space-y-4">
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
                <div>
                  <label className="block text-xs font-medium text-[#1B1A18] mb-1">Administrator Username</label>
                  <input
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    className="w-full rounded-[12px] border border-[#D1CDC7] bg-white px-3 py-2 text-sm text-[#000000] focus:border-[#000000] focus:outline-none"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#1B1A18] mb-1">
                    Password {isSetup && "(min 10 chars)"}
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
                {!isSetup && authStatus.totp_required && (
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
                <button
                  type="submit"
                  className="w-full h-[44px] flex items-center justify-center gap-2 rounded-[12px] bg-[#CBD810] hover:bg-[#EEF773] px-4 text-sm font-semibold text-[#000000] transition-colors"
                >
                  <Lock className="w-4 h-4" />
                  {isSetup ? "Initialize CrowdGuard AI" : "Sign In"}
                </button>
              </form>
            </div>
          </div>
        )}
      </div>
    );
  }

  const navItems: Array<{ id: NavTab; label: string; icon: React.ReactNode; badge?: number }> = [
    { id: "overview", label: "Overview", icon: <LayoutDashboard className="w-4 h-4 shrink-0" /> },
    { id: "cameras", label: "Live Monitoring", icon: <img src="/icons/camera.svg" alt="" className="w-4 h-4 shrink-0" /> },
    { id: "zones", label: "Zones & Counting", icon: <Layers className="w-4 h-4 shrink-0" /> },
    { id: "atzri", label: "ATZRI Risk", icon: <img src="/icons/atzri.svg" alt="" className="w-4 h-4 shrink-0" /> },
    { id: "alerts", label: "Alert Centre", icon: <Bell className="w-4 h-4 shrink-0" />, badge: live?.venue.active_alerts || 0 },
    { id: "analytics", label: "Analytics", icon: <BarChart3 className="w-4 h-4 shrink-0" /> },
  ];

  const activeLabel = navItems.find((n) => n.id === tab)?.label || "Control Room";

  const dockItems: DockItemData[] = navItems.map((item) => ({
    icon: item.icon,
    label: item.label,
    onClick: () => setTab(item.id),
    active: tab === item.id,
    badge: item.badge,
  }));

  return (
    <div className={darkMode ? "relative min-h-screen cs-bg-dark flex overflow-x-hidden" : "relative min-h-screen cs-bg-light flex overflow-x-hidden"}>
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
              <img src="/icons/shield.svg" alt="CrowdGuard AI" className="w-7 h-7" />
            </div>
            {sidebarOpen && (
              <div className="min-w-0">
                <div className="font-bold text-sm truncate">CrowdGuard AI</div>
                <div className={`text-[10px] font-mono-data uppercase tracking-wider truncate ${darkMode ? "text-gray-400" : "text-slate-500"}`}>Aegis Room</div>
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
          {tab === "overview" ? (
            <OverviewPanel token={token} live={live} darkMode={darkMode} onNavigate={(next) => setTab(next)} />
          ) : tab === "cameras" ? (
            <CameraWall token={token} />
          ) : tab === "zones" ? (
            <ZonesPanel token={token} live={live} />
          ) : tab === "atzri" ? (
            <ATZRIPanel live={live} />
          ) : tab === "alerts" ? (
            <AlertsPanel token={token} />
          ) : (
            <AnalyticsPanel token={token} />
          )}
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
