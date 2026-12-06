import { useEffect, useState } from "react";
import {
  Activity,
  ArrowRight,
  BarChart3,
  Bell,
  Building2,
  Camera,
  Check,
  ChevronDown,
  Cpu,
  Database,
  EyeOff,
  FileText,
  Gauge,
  Layers,
  Lock,
  Menu,
  Radio,
  Server,
  Shield,
  ShieldAlert,
  Smartphone,
  Users,
  Video,
  X,
} from "lucide-react";

interface PublicHealth {
  status: string;
  service: string;
  db: string;
  redis: string;
}

interface LandingPageProps {
  isSetup: boolean;
  publicHealth: PublicHealth | null;
  onOpenLogin: () => void;
  onOpenRegister: () => void;
}

const MEGA_MENU_ITEMS = [
  {
    title: "Live & Mobile Ingest",
    desc: "Webcam, USB, RTSP, HTTP/IP, Phone Pairing (/connect) & Local File Streams",
    icon: <Camera className="w-4 h-4 text-white" />,
    target: "#workflow",
  },
  {
    title: "Zones & Tripwires",
    desc: "Polygonal restricted/danger zones & directional IN/OUT counting",
    icon: <Layers className="w-4 h-4 text-white" />,
    target: "#workflow",
  },
  {
    title: "ATZRI 7+1 & Predictive AI",
    desc: "7 camera signals + weather/AQI, counterflow & 1–5 min trend forecast",
    icon: <Activity className="w-4 h-4 text-white" />,
    target: "#atzri-intelligence",
  },
  {
    title: "Zero-Persistence Privacy",
    desc: "In-memory RAM processing, zero disk video/snapshots & optional blur",
    icon: <EyeOff className="w-4 h-4 text-white" />,
    target: "#privacy-security",
  },
  {
    title: "Multi-Venue RBAC & Security",
    desc: "Org/venue isolation, 9 roles, TOTP 2FA & encrypted camera URIs",
    icon: <Building2 className="w-4 h-4 text-white" />,
    target: "#privacy-security",
  },
  {
    title: "Playbooks & Responder PWA",
    desc: "P1–P4 alert triage, incident lifecycle, playbooks & mobile dispatch",
    icon: <Users className="w-4 h-4 text-white" />,
    target: "#workflow",
  },
];

const WORKFLOW_TABS = [
  {
    num: "01",
    label: "Camera & Mobile Ingest",
    title: "Connect fixed cameras, video files, or paired mobile phones",
    body: "Ingest built-in webcams, USB secondary cameras, RTSP/IP feeds, HTTP webcams, paired phone browser cameras (/connect via QR/token), or local server-side video/photo streams (persistent media uploads are disabled). Workers isolate per-camera state and surface explicit OFFLINE or DEGRADED status on disconnect.",
    image: "/images/workflow/01-ingest.jpg",
  },
  {
    num: "02",
    label: "Anonymous Vision",
    title: "YOLOv8n + ByteTrack without facial recognition",
    body: "Local CPU inference (PyTorch or ONNX Runtime) detects people and assigns temporary camera-scoped ByteTrack IDs. Zero facial recognition, zero biometric templates, zero cross-camera identity matching, and optional live face blurring on MJPEG streams.",
    image: "/images/workflow/02-tracking.jpg",
  },
  {
    num: "03",
    label: "Zones & Tripwires",
    title: "Map entrances, restricted areas & directional flow",
    body: "Draw polygon zones (normal, entry/exit, restricted, danger) with calibrated capacities and area (m²), plus directional IN/OUT tripwires per camera. Compute real-time occupancy, density (p/m²), counterflow vectors, and stationary accumulation.",
    image: "/images/workflow/03-zones.jpg",
  },
  {
    num: "04",
    label: "ATZRI & Predictive AI",
    title: "7+1 temporal risk scoring & short-horizon trend forecasting",
    body: "ATZRI fuses density, occupancy, movement intensity, flow inconsistency, zone violations, exit congestion, and temporal persistence with a bounded environmental stress score (Heat Index, US AQI, WMO weather), EMA smoothing, 3-point hysteresis, and 1–5 min heuristic trend bands.",
    image: "/images/workflow/04-atzri.jpg",
  },
  {
    num: "05",
    label: "Alerts & Playbooks",
    title: "P1–P4 prioritized alerts & automated response playbooks",
    body: "Rule-based thresholds, counterflow spikes, and restricted-zone intrusions trigger deduplicated P1–P4 prioritized alerts, WebSocket push updates, audio chimes, and guided Response Playbooks that escalate into tracked incidents.",
    image: "/images/workflow/05-alerts.jpg",
  },
  {
    num: "06",
    label: "Responder Dispatch",
    title: "Coordinate field teams via Responder PWA & one-time links",
    body: "Dispatch field responders using either the mobile-ready Responder PWA or unique one-time token URLs (/respond/{token}) to review incident context, acknowledge assignments, update field status, and close incidents with full audit trails.",
    image: "/images/workflow/06-dispatch.jpg",
  },
];

const TECH_SUITE = [
  {
    title: "ATZRI 7+1 Temporal Engine",
    desc: "Evaluates 7 normalized camera indicators plus bounded environmental stress (Heat Index, AQI, weather) with EMA smoothing and 3-point hysteresis.",
    icon: <Cpu className="w-7 h-7 text-white" />,
  },
  {
    title: "Zero-Persistence Privacy",
    desc: "In-memory 60-frame ring buffer only—zero disk snapshots, zero recorded video clips, zero biometric databases, and optional live face blurring.",
    icon: <EyeOff className="w-7 h-7 text-white" />,
  },
  {
    title: "Multi-Source & Mobile Pairing",
    desc: "Unified wall for Built-in Webcam, USB Secondary, HTTP/IP, RTSP streams, Phone Browser Cameras (/connect), and local video/photo streams.",
    icon: <Smartphone className="w-7 h-7 text-white" />,
  },
  {
    title: "Flow & Predictive Intelligence",
    desc: "Per-zone optical flow detects counterflow and bottlenecks even below capacity, paired with 1–5 min trend forecasts, anomaly flags, and evacuation ranking.",
    icon: <Radio className="w-7 h-7 text-white" />,
  },
  {
    title: "Playbooks & P1–P4 Triage",
    desc: "Prioritizes alerts from P1 to P4 using severity, ATZRI level, zone type, escalation state, and responder availability, with structured Response Playbooks.",
    icon: <Bell className="w-7 h-7 text-white" />,
  },
  {
    title: "Responder PWA & Token Links",
    desc: "Manage responder teams, skills, and availability; dispatch via Responder PWA or frictionless one-time /respond/{token} coordination links.",
    icon: <Users className="w-7 h-7 text-white" />,
  },
  {
    title: "Multi-Venue RBAC Isolation",
    desc: "Organization and venue scoping across 9 default RBAC roles (super_admin, org_admin, venue_admin, ops_manager, operator, responder, etc.) with IDOR/BOLA guards.",
    icon: <Building2 className="w-7 h-7 text-white" />,
  },
  {
    title: "Bounded Adaptive Scheduler",
    desc: "Priority-aware FIFO inference scheduler with anti-starvation aging, strict concurrency caps, and separated adaptive-skip vs dropped-frame telemetry.",
    icon: <Gauge className="w-7 h-7 text-white" />,
  },
  {
    title: "Analytics & Local-First Security",
    desc: "Persistent aggregate OccupancySnapshots, PDF/CSV exports, Argon2 hashing, JWT + HttpOnly cookies, TOTP 2FA, and Fernet-encrypted camera URIs.",
    icon: <Lock className="w-7 h-7 text-white" />,
  },
];

const FAQS = [
  {
    q: "Does the system use facial recognition or store camera video on disk?",
    a: "No. The system uses YOLOv8n person detection and temporary camera-scoped ByteTrack IDs strictly in RAM (via a bounded 60-frame ring buffer) for occupancy, flow, and ATZRI risk calculation. No facial recognition, no biometric database, and no persistent camera snapshots or video clips are saved to disk. Only aggregate OccupancySnapshot counts are stored for historical analytics.",
  },
  {
    q: "How is ATZRI different from a simple people-counter threshold?",
    a: "A raw headcount cannot distinguish 30 people walking calmly in an open concourse from 30 people packed in counterflow near an exit. ATZRI combines seven camera risk signals (density, occupancy, movement intensity, flow inconsistency, restricted/danger-zone intrusion, exit congestion, and temporal persistence) plus a bounded environmental contribution (Heat Index, US AQI, severe weather) with EMA smoothing and hysteresis.",
  },
  {
    q: "What happens if a camera disconnects, stalls, or CPU load spikes?",
    a: "Disconnected cameras are never treated as empty safe zones. Workers transition to OFFLINE/DEGRADED, reset stale tracking state, and attenuate ATZRI update rates on low reliability. Under heavy multi-camera load, the Bounded Adaptive Scheduler enforces strict concurrency limits with priority-aware aging and reports adaptive_skipped_frames separately from capture failures or overflow drops in System Health.",
  },
  {
    q: "Which camera sources and mobile devices are supported?",
    a: "The system supports Built-in Webcams, USB Secondary Cameras, HTTP/IP Webcams, RTSP streams, Local/Sample Video or Photo paths (persistent media uploads are disabled for privacy), and Mobile Phone Browser Cameras paired via QR/token at /connect over HTTPS/WebSockets.",
  },
  {
    q: "Does the system support multiple venues, organizations, and user roles?",
    a: "Yes. Organizations and Venues isolate cameras, zones, alerts, incidents, responders, and analytics. Nine default RBAC roles (super_admin, org_admin, venue_admin, ops_manager, security_supervisor, operator, technical_operator, medical_responder, responder) enforce backend authorization, alongside TOTP 2FA, Argon2 password hashing, and Fernet encryption for stored camera credentials.",
  },
  {
    q: "Can it run on standard CPU hardware without an NVIDIA CUDA GPU?",
    a: "Yes. The entire vision pipeline runs on standard CPU hardware using PyTorch or ONNX Runtime (CPUExecutionProvider). In single-stream CPU benchmarks on Intel Core i7-1360P (640x360), YOLOv8n-ONNX + ByteTrack achieved 31.2 FPS (32.06 ms mean latency) and PyTorch + ByteTrack achieved 26.75 FPS, while 4-camera sustained CPU operation maintained 17.0–17.8 aggregate FPS with zero unintended drops.",
  },
  {
    q: "How do field responders receive and update incident dispatches?",
    a: "Field responders can use the dedicated Responder PWA (with mobile layout, incident queue, status updates, and venue scoping) or receive unique one-time coordination token links (/respond/{token}) without requiring a full administrator account.",
  },
];

export function LandingPage({ isSetup, publicHealth, onOpenLogin, onOpenRegister }: LandingPageProps) {
  const [scrolled, setScrolled] = useState(false);
  const [megaOpen, setMegaOpen] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [activeTab, setActiveTab] = useState(0);
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 40);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  function scrollTo(id: string) {
    setMegaOpen(false);
    setMobileMenuOpen(false);
    const el = document.querySelector(id);
    if (el) el.scrollIntoView({ behavior: "smooth" });
  }

  const currentTab = WORKFLOW_TABS[activeTab];

  return (
    <div className="min-h-screen corp-body relative overflow-x-hidden">
      {/* Sticky Header & Mega Menu */}
      <header
        className={`sticky top-0 z-40 transition-all duration-300 border-b ${
          scrolled
            ? "bg-white text-[#0f212d] border-[#e3e3e3] shadow-sm"
            : "bg-[#0f212d] text-white border-[#24494d]"
        }`}
      >
        <div className="max-w-[1280px] mx-auto px-4 sm:px-8 h-[72px] flex items-center justify-between gap-4">
          <a href="#top" className="flex items-center gap-3 shrink-0">
            <img
              src="/images/system-emblem.svg"
              alt="AI-Powered, Privacy-Preserving Crowd Monitoring, Risk Assessment and Emergency Response Management System"
              className="h-10 w-10 rounded-[10px] object-contain shrink-0"
            />
            <div className="hidden sm:block leading-tight">
              <div className="text-[13px] font-bold tracking-tight">
                AI-Powered Crowd Monitoring
              </div>
              <div className={`text-[11px] font-medium ${scrolled ? "text-slate-500" : "text-slate-300"}`}>
                Risk Assessment &amp; Emergency Response
              </div>
            </div>
          </a>

          <nav className="hidden lg:flex items-center gap-6 text-[14px] font-medium">
            <div
              className="relative"
              onMouseEnter={() => setMegaOpen(true)}
              onMouseLeave={() => setMegaOpen(false)}
            >
              <button
                type="button"
                onClick={() => setMegaOpen((o) => !o)}
                className="inline-flex items-center gap-1.5 py-2 hover:text-[#df2f2f] transition-colors"
              >
                <span>Platform</span>
                <ChevronDown className={`w-4 h-4 transition-transform ${megaOpen ? "rotate-180" : ""}`} />
              </button>

              {megaOpen && (
                <div className="absolute left-0 top-full pt-2 w-[680px] max-w-[calc(100vw-2rem)]">
                  <div className="rounded-[15px] bg-white text-[#0f212d] border border-[#e3e3e3] shadow-2xl p-6 grid grid-cols-3 gap-4">
                    {MEGA_MENU_ITEMS.map((item) => (
                      <button
                        key={item.title}
                        type="button"
                        onClick={() => scrollTo(item.target)}
                        className="flex items-start gap-3 p-2.5 rounded-[12px] hover:bg-[#f7f7f7] text-left transition-colors"
                      >
                        <div className="w-[35px] h-[35px] rounded-lg bg-[#0f212d] flex items-center justify-center shrink-0">
                          {item.icon}
                        </div>
                        <div>
                          <div className="text-[14px] font-bold text-[#0f212d]">{item.title}</div>
                          <div className="text-[12px] text-slate-500 leading-snug mt-0.5">{item.desc}</div>
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <button type="button" onClick={() => scrollTo("#stats")} className="hover:text-[#df2f2f] transition-colors">
              Overview
            </button>
            <button type="button" onClick={() => scrollTo("#atzri-intelligence")} className="hover:text-[#df2f2f] transition-colors">
              ATZRI &amp; AI
            </button>
            <button type="button" onClick={() => scrollTo("#workflow")} className="hover:text-[#df2f2f] transition-colors">
              Workflow
            </button>
            <button type="button" onClick={() => scrollTo("#tech-suite")} className="hover:text-[#df2f2f] transition-colors">
              Capabilities
            </button>
            <button type="button" onClick={() => scrollTo("#privacy-security")} className="hover:text-[#df2f2f] transition-colors">
              Privacy &amp; Security
            </button>
            <button type="button" onClick={() => scrollTo("#deployment")} className="hover:text-[#df2f2f] transition-colors">
              Stack
            </button>
            <button type="button" onClick={() => scrollTo("#faq")} className="hover:text-[#df2f2f] transition-colors">
              FAQ
            </button>
          </nav>

          <div className="hidden md:flex items-center gap-3 shrink-0">
            {!isSetup && (
              <button
                type="button"
                onClick={onOpenRegister}
                className={`px-4 py-2 rounded-[50px] border text-[13px] font-semibold transition-colors ${
                  scrolled
                    ? "border-[#0f212d] text-[#0f212d] hover:bg-[#f7f7f7]"
                    : "border-[#24494d] text-white hover:bg-[#131d2b]"
                }`}
              >
                Create Account
              </button>
            )}
            <button
              type="button"
              onClick={onOpenLogin}
              className="corp-pill-btn btn-pulse-red bg-[#df2f2f] hover:bg-[#c82323] text-white px-5 py-2.5 text-[14px] font-semibold transition-colors"
            >
              {isSetup ? "Initialize" : "Sign In"}
            </button>
          </div>

          <button
            type="button"
            onClick={() => setMobileMenuOpen((v) => !v)}
            aria-label="Toggle menu"
            className="lg:hidden p-2 rounded-lg"
          >
            {mobileMenuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
          </button>
        </div>

        {mobileMenuOpen && (
          <div className="lg:hidden bg-[#131d2b] text-white border-t border-[#24494d] px-4 py-4 space-y-2.5">
            <button type="button" onClick={() => scrollTo("#stats")} className="block w-full text-left py-1.5 text-sm">
              Platform Overview
            </button>
            <button type="button" onClick={() => scrollTo("#atzri-intelligence")} className="block w-full text-left py-1.5 text-sm">
              ATZRI 7+1 &amp; Predictive AI
            </button>
            <button type="button" onClick={() => scrollTo("#workflow")} className="block w-full text-left py-1.5 text-sm">
              End-to-End Workflow
            </button>
            <button type="button" onClick={() => scrollTo("#tech-suite")} className="block w-full text-left py-1.5 text-sm">
              Capabilities Suite
            </button>
            <button type="button" onClick={() => scrollTo("#privacy-security")} className="block w-full text-left py-1.5 text-sm">
              Privacy &amp; Security
            </button>
            <button type="button" onClick={() => scrollTo("#deployment")} className="block w-full text-left py-1.5 text-sm">
              Sources &amp; Tech Stack
            </button>
            <button type="button" onClick={() => scrollTo("#faq")} className="block w-full text-left py-1.5 text-sm">
              FAQ
            </button>
            <div className="pt-2 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={onOpenLogin}
                className="corp-pill-btn bg-[#df2f2f] text-white px-4 py-2 text-xs font-semibold"
              >
                {isSetup ? "Initialize Control Room" : "Sign In"}
              </button>
              {!isSetup && (
                <button
                  type="button"
                  onClick={onOpenRegister}
                  className="corp-pill-btn border border-white/40 text-white px-4 py-2 text-xs font-semibold"
                >
                  Create Account
                </button>
              )}
            </div>
          </div>
        )}
      </header>

      {/* Hero Section with 4 Floating Corner Badges */}
      <section id="top" className="relative bg-[#0f212d] text-white overflow-hidden py-24 sm:py-32 px-4 sm:px-8">
        <img
          src="/images/system-emblem.svg"
          alt=""
          aria-hidden="true"
          className="absolute inset-0 w-full h-full object-cover object-center opacity-25"
        />
        <div
          aria-hidden="true"
          className="absolute inset-0"
          style={{
            background: "radial-gradient(circle at 50% 45%, rgba(36,73,77,0.35) 0%, rgba(15,33,45,0.92) 70%, #131d2b 100%)",
          }}
        />

        <div className="hidden md:flex corp-float absolute top-8 left-8 lg:left-16 z-10 items-center gap-2.5 rounded-[15px] bg-[#131d2b]/90 border border-[#24494d] px-4 py-2.5 shadow-xl">
          <span className="w-8 h-8 rounded-full bg-[#70aa26]/20 text-[#70aa26] flex items-center justify-center">
            <Shield className="w-4 h-4" />
          </span>
          <div className="text-left">
            <div className="text-[11px] font-bold uppercase tracking-wider text-[#70aa26]">Zero-Persistence Privacy</div>
            <div className="text-[12px] text-white/90">No Biometrics · No Disk Video</div>
          </div>
        </div>

        <div
          className="hidden md:flex corp-float absolute top-8 right-8 lg:right-16 z-10 items-center gap-2.5 rounded-[15px] bg-[#131d2b]/90 border border-[#24494d] px-4 py-2.5 shadow-xl"
          style={{ animationDelay: "1.1s" }}
        >
          <span className="w-8 h-8 rounded-full bg-[#df2f2f]/20 text-[#df2f2f] flex items-center justify-center">
            <Activity className="w-4 h-4" />
          </span>
          <div className="text-left">
            <div className="text-[11px] font-bold uppercase tracking-wider text-[#df2f2f]">ATZRI 7+1 &amp; AI</div>
            <div className="text-[12px] text-white/90">Flow · Env · Trend Forecast</div>
          </div>
        </div>

        <div
          className="hidden md:flex corp-float absolute bottom-8 left-8 lg:left-16 z-10 items-center gap-2.5 rounded-[15px] bg-[#131d2b]/90 border border-[#24494d] px-4 py-2.5 shadow-xl"
          style={{ animationDelay: "2s" }}
        >
          <span className="w-8 h-8 rounded-full bg-[#70aa26]/20 text-[#70aa26] flex items-center justify-center">
            <Camera className="w-4 h-4" />
          </span>
          <div className="text-left">
            <div className="text-[11px] font-bold uppercase tracking-wider text-[#70aa26]">6 Ingest Modes</div>
            <div className="text-[12px] text-white/90">Webcam · USB · RTSP · Mobile · File</div>
          </div>
        </div>

        <div
          className="hidden md:flex corp-float absolute bottom-8 right-8 lg:right-16 z-10 items-center gap-2.5 rounded-[15px] bg-[#131d2b]/90 border border-[#24494d] px-4 py-2.5 shadow-xl"
          style={{ animationDelay: "0.6s" }}
        >
          <span className="w-8 h-8 rounded-full bg-[#70aa26]/20 text-[#70aa26] flex items-center justify-center">
            <Check className="w-4 h-4" />
          </span>
          <div className="text-left">
            <div className="text-[11px] font-bold uppercase tracking-wider text-[#70aa26]">Live /healthz</div>
            <div className="text-[12px] text-white/90">
              {publicHealth ? `${publicHealth.status} · db: ${publicHealth.db}` : "Checking..."}
            </div>
          </div>
        </div>

        <div className="relative z-10 max-w-3xl mx-auto text-center space-y-6 wow-fade-up">
          <span className="inline-flex items-center gap-2 rounded-[50px] border border-[#24494d] bg-[#131d2b]/90 px-4 py-1.5 text-[12px] font-semibold tracking-wider uppercase text-[#70aa26]">
            <span className="w-2 h-2 rounded-full bg-[#70aa26] shrink-0" />
            AI-Powered, Privacy-Preserving Crowd Monitoring &amp; Risk Assessment
          </span>

          <h1 className="text-[36px] sm:text-[50px] font-black leading-[1.08] tracking-[-0.8px] text-white">
            Real-Time Crowd Safety, Built for Privacy.
          </h1>

          <h5 className="text-[16px] sm:text-[18px] font-normal leading-[1.67] text-slate-300 max-w-2xl mx-auto">
            An AI-Powered, Privacy-Preserving Crowd Monitoring, Risk Assessment and Emergency Response Management System
            unifying YOLOv8n + ByteTrack vision, ATZRI 7+1 scoring, multi-venue RBAC, and Responder PWA dispatch.
          </h5>

          <div className="pt-2 flex flex-wrap items-center justify-center gap-4">
            <button
              type="button"
              onClick={onOpenLogin}
              className="corp-pill-btn btn-pulse-red bg-[#df2f2f] hover:bg-[#c82323] text-white px-8 py-4 text-[16px] font-bold inline-flex items-center gap-2 transition-transform hover:scale-105"
            >
              <span>{isSetup ? "Initialize Control Room" : "Enter Control Room"}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
            {!isSetup && (
              <button
                type="button"
                onClick={onOpenRegister}
                className="corp-pill-btn border border-white/30 hover:border-[#70aa26] hover:bg-[#131d2b] text-white px-7 py-4 text-[15px] font-semibold transition-all"
              >
                Create Account
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Bento Impact Stats & Control Room Overview */}
      <section id="stats" className="bg-white py-20 px-4 sm:px-8 border-b border-[#e3e3e3]">
        <div className="max-w-[1280px] mx-auto grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-6 space-y-6">
            <div>
              <span className="text-[12px] font-bold uppercase tracking-widest text-[#70aa26]">
                System Architecture
              </span>
              <h2 className="text-[34px] font-semibold text-[#0f212d] mt-1 leading-tight">
                Complete Situational Awareness in One Control Room
              </h2>
              <p className="text-[15px] text-slate-600 mt-3 leading-relaxed">
                Monitor multi-venue camera walls, polygon zones, tripwire crossings, ATZRI risk breakdowns, active
                incidents, response playbooks, and live worker health without storing raw video or facial biometrics.
              </p>
            </div>

            <div className="grid grid-cols-2 gap-5">
              {[
                {
                  val: "7+1",
                  label: "ATZRI Camera & Env Signals",
                  icon: <Activity className="w-10 h-10 text-[#df2f2f]" />,
                },
                {
                  val: "6",
                  label: "Camera & Mobile Ingest Modes",
                  icon: <Camera className="w-10 h-10 text-[#70aa26]" />,
                },
                {
                  val: "0",
                  label: "Biometrics or Disk Video Saved",
                  icon: <EyeOff className="w-10 h-10 text-[#df2f2f]" />,
                },
                {
                  val: "9",
                  label: "Default RBAC Roles & Venue Scope",
                  icon: <Building2 className="w-10 h-10 text-[#70aa26]" />,
                },
              ].map((s) => (
                <div key={s.label} className="group corp-card p-6 border border-[#e3e3e3]">
                  <div className="stat-icon-hover mb-3">{s.icon}</div>
                  <div className="text-[36px] sm:text-[42px] font-black text-[#0f212d] leading-none">{s.val}</div>
                  <div className="text-[14px] font-semibold text-slate-600 mt-2">{s.label}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="lg:col-span-6 flex justify-center">
            <div className="rounded-[15px] overflow-hidden border border-[#e3e3e3] shadow-[0_12px_24px_-10px_rgba(0,0,0,0.5)]">
              <img
                src="/images/control-room-overview.png"
                alt="AI-Powered, Privacy-Preserving Crowd Monitoring, Risk Assessment and Emergency Response Management System Control Room"
                loading="lazy"
                className="w-full h-auto block object-cover"
              />
            </div>
          </div>
        </div>
      </section>

      {/* ATZRI 7+1 & AI Crowd Intelligence Deep Dive */}
      <section id="atzri-intelligence" className="bg-[#0f212d] text-white py-20 px-4 sm:px-8 border-b border-[#24494d]">
        <div className="max-w-[1280px] mx-auto grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-6 order-2 lg:order-1">
            <div className="rounded-[15px] overflow-hidden border border-[#24494d] shadow-2xl bg-[#131d2b]">
              <img
                src="/images/atzri-multi-signal.jpg"
                alt="ATZRI 7+1 multi-signal risk engine and predictive horizon"
                loading="lazy"
                className="w-full h-auto block object-cover"
              />
            </div>
          </div>

          <div className="lg:col-span-6 order-1 lg:order-2 space-y-5">
            <span className="text-[12px] font-bold uppercase tracking-widest text-[#70aa26]">
              Adaptive Risk &amp; Predictive Intelligence
            </span>
            <h2 className="text-[34px] font-semibold text-white leading-tight">
              ATZRI 7+1 Risk Engine &amp; Per-Zone Flow Analytics
            </h2>
            <p className="text-[15px] text-slate-300 leading-relaxed">
              Raw occupancy counts miss dangerous crowd dynamics. This platform combines YOLOv8n (PyTorch or ONNX
              Runtime) and ByteTrack with per-zone optical flow and environmental telemetry to explain{" "}
              <span className="text-white font-semibold">why</span> risk is rising.
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 pt-2">
              {[
                {
                  title: "7 Normalized Vision Signals",
                  text: "Density (wD), Occupancy (wO), Movement Intensity (wM), Flow Inconsistency (wF), Restricted/Danger Intrusion (wZ), Exit Congestion (wE), Persistence (wP).",
                },
                {
                  title: "Non-Double-Counted Env Risk",
                  text: "Fuses Heat Index / Apparent Temp, US AQI, and WMO severe weather; stale data is attenuated (0.5x) and missing data never dilutes camera risk.",
                },
                {
                  title: "Flow, Anomaly & Evacuation",
                  text: "Detects sub-capacity counterflow, stationary accumulation, congestion bottlenecks, and ranks zones for evacuation priority.",
                },
                {
                  title: "1–5 Min Heuristic Forecast",
                  text: "Requires >=5 observations before issuing 1, 3, and 5 min trend forecasts with a residual-RMSE heuristic uncertainty band and early warnings.",
                },
              ].map((card) => (
                <div key={card.title} className="rounded-[12px] bg-[#131d2b] border border-[#24494d] p-4">
                  <div className="text-[14px] font-bold text-[#70aa26]">{card.title}</div>
                  <p className="text-[13px] text-slate-300 mt-1.5 leading-relaxed">{card.text}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Interactive Workflow Tabs */}
      <section id="workflow" className="bg-[#f7f7f7] py-20 px-4 sm:px-8 border-b border-[#e3e3e3]">
        <div className="max-w-[1280px] mx-auto">
          <div className="text-center max-w-2xl mx-auto mb-12">
            <span className="text-[12px] font-bold uppercase tracking-widest text-[#df2f2f]">
              End-to-End Pipeline
            </span>
            <h2 className="text-[34px] font-semibold text-[#0f212d] mt-1">
              From Multi-Source Ingest to Field Responder Dispatch
            </h2>
          </div>

          <div className="hidden md:grid grid-cols-6 border-b border-[#e3e3e3] mb-10">
            {WORKFLOW_TABS.map((t, idx) => (
              <button
                key={t.num}
                type="button"
                onClick={() => setActiveTab(idx)}
                className={`pb-4 text-center text-[13px] font-semibold transition-all border-b-[3px] px-2 ${
                  activeTab === idx
                    ? "border-[#70aa26] text-[#0f212d]"
                    : "border-transparent text-slate-500 hover:text-[#0f212d]"
                }`}
              >
                <span className="text-[11px] font-bold text-[#70aa26] mr-1">{t.num}</span>
                {t.label}
              </button>
            ))}
          </div>

          <div className="hidden md:grid grid-cols-12 gap-10 items-center bg-white rounded-[15px] p-8 lg:p-12 shadow-[0_2px_14px_-4px_rgba(0,0,0,0.21)]">
            <div className="col-span-6 relative space-y-4 py-4">
              <div
                aria-hidden="true"
                className="text-[110px] font-black leading-none text-[#0f212d] opacity-10 select-none -mb-14"
              >
                {currentTab.num}
              </div>
              <h4 className="relative z-10 text-[24px] font-bold text-[#0f212d]">{currentTab.title}</h4>
              <p className="relative z-10 text-[16px] leading-[1.67] text-slate-600">{currentTab.body}</p>
              <div className="pt-2">
                <button
                  type="button"
                  onClick={onOpenLogin}
                  className="corp-pill-btn bg-[#0f212d] hover:bg-[#131d2b] text-white px-6 py-2.5 text-[14px] font-semibold inline-flex items-center gap-2 transition-colors"
                >
                  <span>Open in Control Room</span>
                  <ArrowRight className="w-4 h-4" />
                </button>
              </div>
            </div>
            <div className="col-span-6 overflow-hidden rounded-[15px] border border-[#e3e3e3] bg-[#0f212d]">
              <img
                src={currentTab.image}
                alt={currentTab.label}
                className="w-full aspect-video object-contain block"
              />
            </div>
          </div>

          <div className="md:hidden space-y-4">
            <div className="flex items-center justify-center gap-2">
              {WORKFLOW_TABS.map((t, idx) => (
                <button
                  key={t.num}
                  type="button"
                  onClick={() => setActiveTab(idx)}
                  className={`w-9 h-9 rounded-full text-xs font-bold transition-colors ${
                    activeTab === idx
                      ? "bg-[#70aa26] text-white"
                      : "bg-white border border-[#e3e3e3] text-[#0f212d]"
                  }`}
                >
                  {t.num}
                </button>
              ))}
            </div>
            <div className="bg-white rounded-[15px] p-6 shadow-[0_2px_14px_-4px_rgba(0,0,0,0.21)] space-y-4">
              <div className="text-[48px] font-black text-[#0f212d] opacity-10 leading-none">{currentTab.num}</div>
              <h4 className="text-[20px] font-bold text-[#0f212d] -mt-6">{currentTab.title}</h4>
              <p className="text-[15px] leading-[1.6] text-slate-600">{currentTab.body}</p>
              <img src={currentTab.image} alt={currentTab.label} className="w-full aspect-video object-contain rounded-[12px] bg-[#0f212d]" />
            </div>
          </div>
        </div>
      </section>

      {/* Complete Capabilities Suite (9 Cards) */}
      <section id="tech-suite" className="bg-white py-24 px-4 sm:px-8 border-b border-[#e3e3e3]">
        <div className="max-w-[1280px] mx-auto">
          <div className="text-center max-w-2xl mx-auto mb-16">
            <span className="text-[12px] font-bold uppercase tracking-widest text-[#70aa26]">
              Everything Included
            </span>
            <h2 className="text-[34px] font-semibold text-[#0f212d] mt-1">
              Platform Technology Suite
            </h2>
            <p className="text-[15px] text-slate-600 mt-2">
              Nine integrated subsystems spanning computer vision, risk scoring, emergency dispatch, multi-venue RBAC,
              and system observability.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-x-8 gap-y-14 pt-4">
            {TECH_SUITE.map((item) => (
              <div
                key={item.title}
                className="group corp-card relative border border-[#e3e3e3] px-7 pt-14 pb-8 text-center"
              >
                <div className="tech-radial-icon w-[69px] h-[69px] rounded-full flex items-center justify-center absolute -top-[34.5px] left-1/2 -translate-x-1/2 shadow-lg">
                  {item.icon}
                </div>
                <h4 className="text-[20px] font-bold text-[#0f212d] mb-3">{item.title}</h4>
                <p className="text-[15px] leading-[1.6] text-slate-600">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Privacy & Enterprise Multi-Venue Security */}
      <section id="privacy-security" className="bg-[#f7f7f7] py-20 px-4 sm:px-8 border-b border-[#e3e3e3]">
        <div className="max-w-[1280px] mx-auto grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-6 space-y-6">
            <div>
              <span className="text-[12px] font-bold uppercase tracking-widest text-[#df2f2f]">
                Privacy &amp; Access Control
              </span>
              <h2 className="text-[34px] font-semibold text-[#0f212d] mt-1 leading-tight">
                Zero-Persistence Privacy &amp; Multi-Venue Isolation
              </h2>
              <p className="text-[15px] text-slate-600 mt-2 leading-relaxed">
                Designed from the ground up so surveillance video never hits disk and organizations stay strictly isolated.
              </p>
            </div>

            <div className="space-y-4">
              <div className="bg-white rounded-[15px] border border-[#e3e3e3] p-6 space-y-2.5">
                <div className="flex items-center gap-2.5 text-[#0f212d] font-bold text-[17px]">
                  <EyeOff className="w-5 h-5 text-[#70aa26]" />
                  <span>Zero-Persistence Camera Pipeline</span>
                </div>
                <ul className="text-[14px] text-slate-600 space-y-1.5 list-disc pl-5">
                  <li>Frames exist only in a bounded 60-frame RAM ring buffer during active processing.</li>
                  <li>Zero <code className="text-xs bg-slate-100 px-1 py-0.5 rounded">cv2.imwrite</code> or disk clip/snapshot storage; legacy media upload/retrieval endpoints reject requests.</li>
                  <li>Anonymous camera-scoped ByteTrack IDs with optional live MJPEG face blurring.</li>
                  <li>Historical analytics store aggregate <code className="text-xs bg-slate-100 px-1 py-0.5 rounded">OccupancySnapshot</code> counts only.</li>
                </ul>
              </div>

              <div className="bg-white rounded-[15px] border border-[#e3e3e3] p-6 space-y-2.5">
                <div className="flex items-center gap-2.5 text-[#0f212d] font-bold text-[17px]">
                  <Lock className="w-5 h-5 text-[#df2f2f]" />
                  <span>RBAC, Multi-Tenancy &amp; Credential Protection</span>
                </div>
                <ul className="text-[14px] text-slate-600 space-y-1.5 list-disc pl-5">
                  <li>9 default RBAC roles (<code className="text-xs bg-slate-100 px-1 py-0.5 rounded">super_admin</code>, <code className="text-xs bg-slate-100 px-1 py-0.5 rounded">org_admin</code>, <code className="text-xs bg-slate-100 px-1 py-0.5 rounded">venue_admin</code>, <code className="text-xs bg-slate-100 px-1 py-0.5 rounded">ops_manager</code>, <code className="text-xs bg-slate-100 px-1 py-0.5 rounded">operator</code>, <code className="text-xs bg-slate-100 px-1 py-0.5 rounded">responder</code>, etc.) with backend IDOR/BOLA guards.</li>
                  <li>Argon2 password hashing, PyJWT HS256 + HttpOnly refresh cookies, login rate limiting, and TOTP 2FA.</li>
                  <li>Fernet-encrypted camera URIs in SQLite WAL; redacted credentials in API responses and logs.</li>
                  <li>Authenticated WebSocket <code className="text-xs bg-slate-100 px-1 py-0.5 rounded">/ws/live</code> with per-tick token &amp; venue-access verification.</li>
                </ul>
              </div>
            </div>
          </div>

          <div className="lg:col-span-6">
            <div className="rounded-[15px] overflow-hidden border border-[#e3e3e3] shadow-[0_12px_24px_-10px_rgba(0,0,0,0.35)] bg-[#0f212d]">
              <img
                src="/images/privacy-architecture.jpg"
                alt="Zero-persistence RAM-only privacy architecture"
                loading="lazy"
                className="w-full h-auto block object-cover"
              />
            </div>
          </div>
        </div>
      </section>

      {/* Supported Sources, Tech Stack & Verified CPU Performance */}
      <section id="deployment" className="bg-white py-20 px-4 sm:px-8 border-b border-[#e3e3e3]">
        <div className="max-w-[1280px] mx-auto">
          <div className="text-center max-w-2xl mx-auto mb-12">
            <span className="text-[12px] font-bold uppercase tracking-widest text-[#70aa26]">
              Architecture &amp; Benchmarks
            </span>
            <h2 className="text-[34px] font-semibold text-[#0f212d] mt-1">
              Supported Sources, Stack &amp; CPU Performance
            </h2>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            <div className="corp-card border border-[#e3e3e3] p-7 space-y-3">
              <div className="w-11 h-11 rounded-xl bg-[#0f212d] text-white flex items-center justify-center">
                <Video className="w-5 h-5" />
              </div>
              <h3 className="text-[19px] font-bold text-[#0f212d]">Video &amp; Camera Sources</h3>
              <ul className="text-[14px] text-slate-600 space-y-1.5">
                <li>• Built-in &amp; USB Secondary Webcams (DirectShow / V4L2)</li>
                <li>• RTSP &amp; HTTP/IP Network Cameras</li>
                <li>• Mobile Phone Browser Cameras (<code className="text-xs bg-slate-100 px-1 rounded">/connect</code>)</li>
                <li>• Local / Sample Video &amp; Photo Streams (uploads disabled)</li>
                <li>• Per-camera bounding box, zone &amp; blur MJPEG streams</li>
              </ul>
            </div>

            <div className="corp-card border border-[#e3e3e3] p-7 space-y-3">
              <div className="w-11 h-11 rounded-xl bg-[#0f212d] text-white flex items-center justify-center">
                <Server className="w-5 h-5" />
              </div>
              <h3 className="text-[19px] font-bold text-[#0f212d]">Core Technology Stack</h3>
              <ul className="text-[14px] text-slate-600 space-y-1.5">
                <li>• <strong>Backend:</strong> Python, FastAPI, SQLAlchemy 2, SQLite WAL</li>
                <li>• <strong>Frontend:</strong> React 19, TypeScript, Vite 6, Tailwind CSS</li>
                <li>• <strong>Vision &amp; AI:</strong> OpenCV, Ultralytics YOLOv8n, ByteTrack (live)</li>
                <li>• <strong>Runtimes:</strong> PyTorch CPU &amp; ONNX Runtime (CPUExecutionProvider)</li>
                <li>• <strong>Realtime &amp; Exports:</strong> WebSockets, ReportLab PDF, CSV</li>
              </ul>
            </div>

            <div className="corp-card border border-[#e3e3e3] p-7 space-y-3">
              <div className="w-11 h-11 rounded-xl bg-[#0f212d] text-white flex items-center justify-center">
                <Database className="w-5 h-5" />
              </div>
              <h3 className="text-[19px] font-bold text-[#0f212d]">Measured CPU Benchmarks</h3>
              <ul className="text-[14px] text-slate-600 space-y-1.5">
                <li>• <strong>ONNX + ByteTrack (45f sample):</strong> 31.2 FPS (32.1 ms mean)</li>
                <li>• <strong>PyTorch + ByteTrack (45f sample):</strong> 26.8 FPS (37.4 ms mean)</li>
                <li>• <strong>4-Cam Sustained (3 min):</strong> 17.0–17.8 agg FPS, 0 drops</li>
                <li>• <strong>Bounded Scheduler:</strong> Priority-aware FIFO + anti-starvation</li>
                <li>• <strong>Health Telemetry:</strong> Separated skips vs drops &amp; timeouts</li>
              </ul>
            </div>
          </div>

          <div className="mt-8 rounded-[15px] bg-[#0f212d] text-white p-6 sm:p-8 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
            <div className="space-y-1">
              <div className="flex items-center gap-2 text-[#70aa26] text-xs font-bold uppercase tracking-wider">
                <FileText className="w-4 h-4" />
                <span>Responder Operations &amp; Diagnostics</span>
              </div>
              <h3 className="text-[20px] font-bold">Ready to inspect live telemetry or configure your venue?</h3>
              <p className="text-[14px] text-slate-300">
                Sign in to the Control Room, pair a mobile camera at <code className="text-white">/connect</code>, or
                check system diagnostics at <code className="text-white">/debug</code>.
              </p>
            </div>
            <div className="flex flex-wrap gap-3 shrink-0">
              <a
                href="/connect"
                className="corp-pill-btn border border-white/30 hover:border-[#70aa26] text-white px-5 py-2.5 text-[14px] font-semibold transition-colors"
              >
                Pair Mobile Camera
              </a>
              <button
                type="button"
                onClick={onOpenLogin}
                className="corp-pill-btn bg-[#df2f2f] hover:bg-[#c82323] text-white px-6 py-2.5 text-[14px] font-semibold inline-flex items-center gap-2 transition-colors"
              >
                <span>{isSetup ? "Initialize Control Room" : "Open Control Room"}</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* FAQ Accordion */}
      <section id="faq" className="bg-[#f7f7f7] py-20 px-4 sm:px-8">
        <div className="max-w-4xl mx-auto">
          <div className="text-center mb-12">
            <span className="text-[12px] font-bold uppercase tracking-widest text-[#df2f2f]">
              Architecture &amp; Privacy
            </span>
            <h2 className="text-[34px] font-semibold text-[#0f212d] mt-1">
              Frequently Asked Questions
            </h2>
          </div>

          <div className="bg-white rounded-[15px] p-6 sm:p-8 shadow-[0_2px_14px_-4px_rgba(0,0,0,0.21)]">
            {FAQS.map((item, idx) => {
              const isOpen = openFaq === idx;
              return (
                <div key={item.q} className="border-b border-black last:border-b-0">
                  <button
                    type="button"
                    onClick={() => setOpenFaq(isOpen ? null : idx)}
                    className="w-full py-5 flex items-center justify-between gap-4 text-left"
                  >
                    <span className="text-[18px] font-semibold text-[#0f212d]">{item.q}</span>
                    <span
                      className={`w-9 h-9 rounded-full flex items-center justify-center shrink-0 transition-colors ${
                        isOpen ? "bg-[#df2f2f] text-white" : "bg-[#f7f7f7] text-[#0f212d]"
                      }`}
                    >
                      <ArrowRight
                        className="w-4 h-4 transition-transform duration-300"
                        style={{ transform: isOpen ? "rotate(-135deg)" : "rotate(0deg)" }}
                      />
                    </span>
                  </button>
                  {isOpen && (
                    <div className="pb-5 pr-12 text-[16px] leading-[1.67] text-slate-600 text-justify max-w-3xl">
                      {item.a}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Clean Navy Footer */}
      <footer className="bg-[#0f212d] text-white py-10 px-4 sm:px-8 border-t border-[#24494d]">
        <div className="max-w-[1280px] mx-auto flex flex-col sm:flex-row sm:items-center justify-between gap-4 text-[13px] text-slate-400">
          <div className="font-semibold text-white">
            AI-Powered, Privacy-Preserving Crowd Monitoring, Risk Assessment and Emergency Response Management System
          </div>
          <div className="flex flex-wrap items-center gap-5">
            <a href="/connect" className="hover:text-white transition-colors">
              Mobile Pairing
            </a>
            <a href="/debug" className="hover:text-white transition-colors">
              Diagnostics
            </a>
            {!isSetup && (
              <button type="button" onClick={onOpenRegister} className="hover:text-white transition-colors">
                Create Account
              </button>
            )}
            <button type="button" onClick={onOpenLogin} className="font-semibold text-white hover:text-[#70aa26]">
              {isSetup ? "Initialize" : "Sign In"}
            </button>
          </div>
        </div>
      </footer>
    </div>
  );
}
