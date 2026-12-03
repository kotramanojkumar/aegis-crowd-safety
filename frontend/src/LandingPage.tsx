import { useEffect, useState } from "react";
import {
  Activity,
  ArrowRight,
  BarChart3,
  Bell,
  Camera,
  Check,
  ChevronDown,
  Cpu,
  EyeOff,
  Layers,
  Lock,
  Menu,
  Radio,
  Shield,
  ShieldAlert,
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
    title: "Live Monitoring",
    desc: "Webcam, USB, RTSP/ONVIF, HTTP & 3 GB video/photo ingest",
    icon: <Camera className="w-4 h-4 text-white" />,
    target: "#workflow",
  },
  {
    title: "Zones & Tripwires",
    desc: "Polygonal restricted zones & directional IN/OUT counting",
    icon: <Layers className="w-4 h-4 text-white" />,
    target: "#workflow",
  },
  {
    title: "ATZRI Risk Engine",
    desc: "7-factor adaptive temporal scoring with hysteresis",
    icon: <Activity className="w-4 h-4 text-white" />,
    target: "#tech-suite",
  },
  {
    title: "Incidents & Alerts",
    desc: "Threshold alerts, WebAudio chimes & incident lifecycle",
    icon: <ShieldAlert className="w-4 h-4 text-white" />,
    target: "#tech-suite",
  },
  {
    title: "Responder Dispatch",
    desc: "One-time token links for field responder contacts",
    icon: <Users className="w-4 h-4 text-white" />,
    target: "#workflow",
  },
  {
    title: "Analytics & Exports",
    desc: "Occupancy trends, evacuation ranking & PDF/CSV reports",
    icon: <BarChart3 className="w-4 h-4 text-white" />,
    target: "#stats",
  },
];

const WORKFLOW_TABS = [
  {
    num: "01",
    label: "Camera Ingest",
    title: "Connect any camera or video source",
    body: "Stream built-in webcams, USB secondary cameras, RTSP/ONVIF feeds, HTTP webcams, or uploaded videos (up to 3 GB, 4 hours) and photos. Streams start automatically and show OFFLINE if disconnected.",
    image: "/images/workflow/01-ingest.jpg",
  },
  {
    num: "02",
    label: "Anonymous Tracking",
    title: "Count people without facial recognition",
    body: "Local person detection and temporary multi-object tracking measure occupancy and movement with zero facial recognition, zero biometric databases, and optional face blur on live streams.",
    image: "/images/workflow/02-tracking.jpg",
  },
  {
    num: "03",
    label: "Zones & Tripwires",
    title: "Map entrances, restricted areas & exits",
    body: "Draw polygon zones with configured capacities and directional IN/OUT tripwires per camera. Track entry/exit counts and detect restricted-zone or danger-zone occupancy.",
    image: "/images/workflow/03-zones.jpg",
  },
  {
    num: "04",
    label: "ATZRI Scoring",
    title: "Adaptive temporal risk beyond raw headcount",
    body: "ATZRI evaluates density, occupancy, movement intensity, flow inconsistency, restricted/danger-zone activity, exit conditions, and temporal persistence with EMA smoothing and hysteresis.",
    image: "/images/workflow/04-atzri.jpg",
  },
  {
    num: "05",
    label: "Alert & Incident",
    title: "Turn verified surges into tracked incidents",
    body: "Overcrowding and rule-based alerts trigger Control Room notifications, audio chimes, and ring-buffered snapshots, and can be converted into tracked incidents with PDF exports.",
    image: "/images/workflow/05-alerts.jpg",
  },
  {
    num: "06",
    label: "Responder Dispatch",
    title: "Coordinate field teams with one-time links",
    body: "Responders are managed as contacts and receive unique one-time token URLs (/respond/{token}) to view incident details and update their status without needing a full account.",
    image: "/images/workflow/06-dispatch.jpg",
  },
];

const TECH_SUITE = [
  {
    title: "ATZRI Temporal Engine",
    desc: "Evaluates 7 normalized safety signals over sliding time windows with EMA smoothing, persistence checks, and hysteresis bands.",
    icon: <Cpu className="w-7 h-7 text-white" />,
  },
  {
    title: "Privacy-First Vision",
    desc: "Runs local person detection and anonymous temporary tracking IDs with optional face blurring and zero biometric storage.",
    icon: <EyeOff className="w-7 h-7 text-white" />,
  },
  {
    title: "Multi-Source Streaming",
    desc: "Supports Built-in Webcam, USB Secondary, HTTP/IP, RTSP/ONVIF streams, and uploaded video/photo analysis in one wall.",
    icon: <Video className="w-7 h-7 text-white" />,
  },
  {
    title: "Per-Zone Optical Flow",
    desc: "Isolates motion magnitude and directional variance inside each polygon zone to detect flow inconsistency.",
    icon: <Radio className="w-7 h-7 text-white" />,
  },
  {
    title: "Incident & Dispatch",
    desc: "Manages the incident lifecycle from creation to closure with PDF exports and one-time responder coordination links.",
    icon: <Bell className="w-7 h-7 text-white" />,
  },
  {
    title: "Local-First Security",
    desc: "Password hashing, JWT + HttpOnly refresh cookies, login rate limiting, URI credential redaction, and audit logging.",
    icon: <Lock className="w-7 h-7 text-white" />,
  },
];

const FAQS = [
  {
    q: "Does CrowdGuard AI use facial recognition or store personal identities?",
    a: "No. CrowdGuard AI uses anonymous person detection and temporary tracking IDs strictly for occupancy, flow, and zone-risk calculation. No facial recognition or biometric database is used, and optional face blurring can be enabled on live MJPEG streams.",
  },
  {
    q: "How is ATZRI different from a simple people-counter threshold?",
    a: "A raw headcount cannot distinguish 30 people walking calmly in a lobby from 30 people packed near an emergency exit. ATZRI combines density, occupancy percentage, movement intensity, flow inconsistency, restricted/danger-zone activity, exit conditions, and temporal persistence with hysteresis.",
  },
  {
    q: "What happens if a camera disconnects or a feed drops?",
    a: "A disconnected camera is never treated as an empty safe crowd. Camera cards show OFFLINE when disconnected, ATZRI attenuates update rate when reliability is low, and /api/v1/health exposes explicit states including CAMERA OFFLINE and DEGRADED DETECTION.",
  },
  {
    q: "Which camera and media sources are supported?",
    a: "Live Monitoring supports Built-in Webcam, USB Secondary Camera, HTTP/IP Webcam, RTSP/ONVIF streams, and Uploaded Video (up to 3 GB and 4 hours) or Photo files.",
  },
  {
    q: "How do field responders receive and update incident dispatches?",
    a: "Responders are registered as contacts rather than full system users. When dispatched to an incident, they receive a unique one-time token link (/respond/{token}) to view incident details and update their response status.",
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
          <a href="#top" className="flex items-center gap-2.5 shrink-0">
            <img
              src="/images/crowdguard-logo-wide.png"
              alt="CrowdGuard AI"
              className="h-11 w-auto rounded-[10px] object-contain"
            />
          </a>

          <nav className="hidden lg:flex items-center gap-7 text-[15px] font-medium">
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
                <div className="absolute left-1/2 -translate-x-1/2 top-full pt-2 w-[720px]">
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
              Impact
            </button>
            <button type="button" onClick={() => scrollTo("#workflow")} className="hover:text-[#df2f2f] transition-colors">
              Workflow
            </button>
            <button type="button" onClick={() => scrollTo("#tech-suite")} className="hover:text-[#df2f2f] transition-colors">
              Tech Suite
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
          <div className="lg:hidden bg-[#131d2b] text-white border-t border-[#24494d] px-4 py-4 space-y-3">
            <button type="button" onClick={() => scrollTo("#stats")} className="block w-full text-left py-1.5 text-sm">
              Impact Stats
            </button>
            <button type="button" onClick={() => scrollTo("#workflow")} className="block w-full text-left py-1.5 text-sm">
              Workflow
            </button>
            <button type="button" onClick={() => scrollTo("#tech-suite")} className="block w-full text-left py-1.5 text-sm">
              Tech Suite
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
          src="/images/crowdguard-emblem.jpg"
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
            <div className="text-[11px] font-bold uppercase tracking-wider text-[#70aa26]">Privacy First</div>
            <div className="text-[12px] text-white/90">Zero Facial Recognition</div>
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
            <div className="text-[11px] font-bold uppercase tracking-wider text-[#df2f2f]">ATZRI Engine</div>
            <div className="text-[12px] text-white/90">7-Factor Temporal Risk</div>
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
            <div className="text-[11px] font-bold uppercase tracking-wider text-[#70aa26]">Multi-Source</div>
            <div className="text-[12px] text-white/90">Webcam · USB · RTSP · Video</div>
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
            <span className="w-2 h-2 rounded-full bg-[#70aa26]" />
            Real-Time Crowd Intelligence &amp; Emergency Response
          </span>

          <h1 className="text-[36px] sm:text-[50px] font-black leading-[1.08] tracking-[-0.8px] text-white">
            Real-Time Crowd Safety, Built for Privacy.
          </h1>

          <h5 className="text-[16px] sm:text-[18px] font-normal leading-[1.67] text-slate-300 max-w-2xl mx-auto">
            CrowdGuard AI fuses multi-camera occupancy, directional tripwires, and Adaptive Temporal Zone-Risk
            Intelligence (ATZRI) in a local Control Room.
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

      {/* Bento Impact Stats (Verified Project Metrics) */}
      <section id="stats" className="bg-white py-20 px-4 sm:px-8 border-b border-[#e3e3e3]">
        <div className="max-w-[1280px] mx-auto grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-6 space-y-6">
            <div>
              <span className="text-[12px] font-bold uppercase tracking-widest text-[#70aa26]">
                System Architecture
              </span>
              <h2 className="text-[34px] font-semibold text-[#0f212d] mt-1 leading-tight">
                Built for Real-Time Control Rooms
              </h2>
            </div>

            <div className="grid grid-cols-2 gap-5">
              {[
                {
                  val: "33/33",
                  label: "Passing Pytest Cases",
                  icon: <Check className="w-10 h-10 text-[#70aa26]" />,
                },
                {
                  val: "7",
                  label: "ATZRI Risk Factors",
                  icon: <Activity className="w-10 h-10 text-[#df2f2f]" />,
                },
                {
                  val: "5",
                  label: "Camera Source Types",
                  icon: <Camera className="w-10 h-10 text-[#70aa26]" />,
                },
                {
                  val: "0",
                  label: "Face Biometrics Stored",
                  icon: <EyeOff className="w-10 h-10 text-[#df2f2f]" />,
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
                alt="CrowdGuard AI Control Room live overview"
                className="w-full h-auto block object-cover"
              />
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
              From Video Ingest to Responder Dispatch
            </h2>
          </div>

          <div className="hidden md:grid grid-cols-6 border-b border-[#e3e3e3] mb-10">
            {WORKFLOW_TABS.map((t, idx) => (
              <button
                key={t.num}
                type="button"
                onClick={() => setActiveTab(idx)}
                className={`pb-4 text-center text-[14px] font-semibold transition-all border-b-[3px] ${
                  activeTab === idx
                    ? "border-[#70aa26] text-[#0f212d]"
                    : "border-transparent text-slate-500 hover:text-[#0f212d]"
                }`}
              >
                <span className="text-[11px] font-bold text-[#70aa26] mr-1.5">{t.num}</span>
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

      {/* Tech Suite Grid */}
      <section id="tech-suite" className="bg-white py-24 px-4 sm:px-8 border-b border-[#e3e3e3]">
        <div className="max-w-[1280px] mx-auto">
          <div className="text-center max-w-2xl mx-auto mb-16">
            <span className="text-[12px] font-bold uppercase tracking-widest text-[#70aa26]">
              Core Capabilities
            </span>
            <h2 className="text-[34px] font-semibold text-[#0f212d] mt-1">
              CrowdGuard AI Technology Suite
            </h2>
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
                <p className="text-[16px] leading-[1.6] text-slate-600 line-clamp-3">{item.desc}</p>
              </div>
            ))}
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

      {/* Clean Navy Footer (Real Project Info Only) */}
      <footer className="bg-[#0f212d] text-white py-10 px-4 sm:px-8 border-t border-[#24494d]">
        <div className="max-w-[1280px] mx-auto flex flex-col sm:flex-row sm:items-center justify-between gap-4 text-[13px] text-slate-400">
          <div>
            <span className="font-semibold text-white">CrowdGuard AI</span> · Privacy-Aware Crowd Monitoring &amp; ATZRI Risk Intelligence
          </div>
          <div className="flex items-center gap-5">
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
