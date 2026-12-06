import { useEffect, useState } from "react";
import {
  Activity,
  ArrowRight,
  BarChart3,
  Calendar,
  Layers,
  RefreshCw,
  ShieldAlert,
  Thermometer,
} from "lucide-react";
import type { LiveTelemetry } from "./ZonesPanel";

interface Props {
  token: string;
  live: LiveTelemetry | null;
  darkMode: boolean;
  wsStatus?: "connecting" | "live" | "offline";
  lastLiveAt?: string | null;
  activeVenueId?: string;
  onRefreshLive?: () => void;
  onNavigate: (tab: "cameras" | "zones" | "atzri" | "alerts" | "analytics") => void;
}

export function OverviewPanel({
  token,
  live,
  darkMode,
  wsStatus = "connecting",
  lastLiveAt = null,
  activeVenueId = "",
  onRefreshLive,
  onNavigate,
}: Props) {
  const [recentAlerts, setRecentAlerts] = useState<
    Array<{ id: string; severity: string; explanation: string; created_at: string }>
  >([]);
  const [envData, setEnvData] = useState<{
    available: boolean;
    stale?: boolean;
    fetched_at?: string | null;
    temperature_c: number | null;
    humidity_pct: number | null;
    heat_risk: string;
  } | null>(null);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const headers = { Authorization: `Bearer ${token}` };
    const vq = activeVenueId ? `?venue_id=${encodeURIComponent(activeVenueId)}` : "";
    setFetchError(null);
    fetch(`/api/v1/alerts${vq}`, { headers, signal: controller.signal })
      .then((r) => {
        if (!r.ok) throw new Error(`Alerts HTTP ${r.status}`);
        return r.json();
      })
      .then((al) => {
        if (al?.items) setRecentAlerts(al.items.slice(0, 5));
      })
      .catch((err) => {
        if (err?.name !== "AbortError") setFetchError("Unable to load overview alerts");
      });
    fetch("/api/v1/environment", { headers, signal: controller.signal })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d) setEnvData(d);
      })
      .catch(() => {});
    return () => controller.abort();
  }, [token, activeVenueId, refreshTick]);

  const cardCls = darkMode
    ? "cs-glass rounded-2xl p-5"
    : "cs-glass-light rounded-2xl p-5";
  const subText = darkMode ? "text-gray-400" : "text-slate-500";
  const headText = darkMode ? "text-white" : "text-slate-900";
  const ctrlCls = darkMode
    ? "bg-[#111] border border-white/5 text-gray-300"
    : "bg-white border border-slate-200 text-slate-700";

  const totalOccupancy = live?.venue.total_occupancy ?? 0;
  const camerasOnline = live?.venue.cameras_online ?? 0;
  const camerasTotal = live?.venue.cameras_total ?? 0;
  const activeAlerts = live?.venue.active_alerts ?? recentAlerts.length;
  const zones = live?.zones || [];
  const telemetryReady = live !== null;

  const highRiskZones = zones.filter((z) => {
    const lvl = (z as unknown as { atzri_level?: string }).atzri_level;
    return lvl === "HIGH" || lvl === "CRITICAL" || z.risk_level === "critical";
  }).length;

  const zoneAtzriScores = zones.map((z) => {
    const raw = z as unknown as { atzri_score?: number; atzri_level?: string };
    return { score: Number(raw.atzri_score ?? 0), level: String(raw.atzri_level ?? "LOW") };
  });
  const hasZoneAtzri = zoneAtzriScores.length > 0;
  const peakZoneAtzri = hasZoneAtzri
    ? zoneAtzriScores.reduce((best, cur) => (cur.score > best.score ? cur : best), zoneAtzriScores[0])
    : { score: 0, level: "LOW" };
  const peakAtzriScore = Math.round(Math.max(0, Math.min(100, peakZoneAtzri.score)));
  const peakAtzriLevel = peakZoneAtzri.level;
  const atzriStrokeColor =
    peakAtzriLevel === "CRITICAL"
      ? "#ef4444"
      : peakAtzriLevel === "HIGH"
      ? "#f97316"
      : peakAtzriLevel === "MODERATE"
      ? "#eab308"
      : "#a855f7";

  const radius = 52;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - ((hasZoneAtzri ? peakAtzriScore : 0) / 100) * circumference;

  const camHealthPct = camerasTotal > 0 ? Math.round((camerasOnline / camerasTotal) * 100) : 100;
  const maxZoneCount = Math.max(1, ...zones.map((z) => z.occupancy || 0));
  const todayLabel = new Date().toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });

  return (
    <div className="space-y-5">
      {/* Aegis Dashboard Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 w-full">
        <div>
          <h1 className={`text-2xl font-bold tracking-tight ${headText}`}>Dashboard</h1>
          <p className={`text-xs ${subText}`}>Real-time crowd telemetry &amp; ATZRI risk intelligence</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-mono-data ${ctrlCls}`}>
            <Calendar className="w-3.5 h-3.5 text-[#60a5fa]" />
            <span>{todayLabel}</span>
          </div>

          <div
            title={lastLiveAt ? `Last telemetry update: ${new Date(lastLiveAt).toLocaleTimeString()}` : "Awaiting WebSocket telemetry"}
            className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-mono-data ${ctrlCls}`}
          >
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                wsStatus === "live" ? "bg-[#22c55e]" : wsStatus === "connecting" ? "bg-amber-400" : "bg-rose-500"
              }`}
            />
            <span>
              {wsStatus === "live"
                ? `Live WS${lastLiveAt ? ` · ${new Date(lastLiveAt).toLocaleTimeString()}` : ""}`
                : wsStatus === "connecting"
                ? "WS Connecting"
                : "WS Offline"}
            </span>
          </div>
          {fetchError && (
            <span className="text-[11px] text-rose-400 font-mono-data">{fetchError}</span>
          )}

          {envData && (
            envData.available && envData.temperature_c !== null ? (
              <div
                title={`Humidity: ${envData.humidity_pct ?? "--"}% · Heat: ${envData.heat_risk}${envData.stale ? " (STALE)" : ""}${envData.fetched_at ? ` · Updated ${new Date(envData.fetched_at).toLocaleTimeString()}` : ""}`}
                className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-mono-data ${ctrlCls}`}
              >
                <Thermometer className={`w-3.5 h-3.5 ${envData.stale ? "text-rose-400" : "text-amber-400"}`} />
                <span>
                  {envData.temperature_c}°C · Heat: {envData.heat_risk}
                  {envData.stale ? " (Stale)" : ""}
                </span>
              </div>
            ) : (
              <div
                title="Environmental telemetry unavailable"
                className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-mono-data ${ctrlCls} text-amber-400`}
              >
                <Thermometer className="w-3.5 h-3.5" />
                <span>Env: Unavailable</span>
              </div>
            )
          )}

          <button
            onClick={() => onNavigate("cameras")}
            className="cs-cta inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs"
          >
            Live Wall <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* 12-Column Bento Grid */}
      <div className="grid grid-cols-12 gap-4">
        {/* Row 1 Left: 3-col Metric Summary Card */}
        <div className={`${cardCls} col-span-12 md:col-span-6 lg:col-span-3 order-1 flex flex-col justify-between gap-4`}>
          <div className="flex items-center gap-2.5">
            <span
              className="aegis-pulse inline-block shrink-0"
              style={{
                backgroundColor: activeAlerts > 0 ? "#ef4444" : "#22c55e",
                color: activeAlerts > 0 ? "#ef4444" : "#22c55e",
              }}
            />
            <span className="aegis-label">Venue Occupancy</span>
          </div>

          <div className={`text-4xl font-black tracking-tight font-mono-data ${headText}`}>
            {totalOccupancy}
          </div>

          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <div className="text-[10px] font-bold uppercase tracking-wider text-gray-400">Entries</div>
                <div className={`text-xs font-bold font-mono-data ${headText}`}>{live?.venue.total_entries ?? 0}</div>
              </div>
              <div>
                <div className="text-[10px] font-bold uppercase tracking-wider text-gray-400">Exits</div>
                <div className={`text-xs font-bold font-mono-data ${headText}`}>{live?.venue.total_exits ?? 0}</div>
              </div>
              <div>
                <div className="text-[10px] font-bold uppercase tracking-wider text-gray-400">Cameras</div>
                <div className={`text-xs font-bold font-mono-data ${headText}`}>{camerasOnline}/{camerasTotal}</div>
              </div>
              <div>
                <div className="text-[10px] font-bold uppercase tracking-wider text-gray-400">Zones</div>
                <div className={`text-xs font-bold font-mono-data ${headText}`}>{zones.length}</div>
              </div>
            </div>

            <div className="h-[2px] w-full rounded-full bg-white/10 overflow-hidden">
              <div
                className="h-full transition-all duration-1000 ease-out"
                style={{
                  width: `${camHealthPct}%`,
                  backgroundColor: activeAlerts > 0 ? "#ef4444" : "#22c55e",
                }}
              />
            </div>
          </div>
        </div>

        {/* Row 1 Center: 6-col Main LIVE Telemetry Card */}
        <div className={`${cardCls} col-span-12 lg:col-span-6 order-3 lg:order-2 flex flex-col justify-between gap-4`}>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <span
                className="aegis-pulse inline-block shrink-0"
                style={{ backgroundColor: "#3b82f6", color: "#3b82f6" }}
              />
              <span className="aegis-label">Live · Control Room Telemetry</span>
            </div>
            <button onClick={() => onNavigate("atzri")} className="text-[11px] font-semibold text-[#60a5fa] hover:underline">
              Inspect ATZRI →
            </button>
          </div>

          <div className="grid grid-cols-3 gap-2.5">
            <div className="rounded-xl border border-[#3b82f6]/20 bg-[#3b82f6]/5 p-3">
              <div className="text-[10px] font-bold uppercase tracking-wider text-[#60a5fa]">Online Feeds</div>
              <div className={`text-2xl font-black font-mono-data mt-1 ${headText}`}>
                {camerasOnline}/{camerasTotal}
              </div>
            </div>
            <div className="rounded-xl border border-white/10 bg-white/5 p-3">
              <div className="text-[10px] font-bold uppercase tracking-wider text-gray-400">Active Alerts</div>
              <div className={`text-2xl font-black font-mono-data mt-1 ${activeAlerts > 0 ? "text-[#ef4444]" : headText}`}>
                {activeAlerts}
              </div>
            </div>
            <div className="rounded-xl border border-[#a855f7]/20 bg-[#a855f7]/5 p-3">
              <div className="text-[10px] font-bold uppercase tracking-wider text-[#a855f7]">High Risk</div>
              <div className={`text-2xl font-black font-mono-data mt-1 ${headText}`}>{highRiskZones}</div>
            </div>
          </div>

          <div className="space-y-3">
            <div className="h-1 w-full rounded-full bg-white/5 overflow-hidden">
              <div
                className="h-full aegis-bar"
                style={{ width: `${hasZoneAtzri ? Math.min(100, Math.max(8, peakAtzriScore)) : 0}%` }}
              />
            </div>

            <div
              className="rounded-xl border border-white/5 p-3 grid grid-cols-2 sm:grid-cols-4 gap-2"
              style={{
                background: darkMode
                  ? "radial-gradient(circle at 50% 0%, rgba(59,130,246,0.12), rgba(12,12,12,0.8) 75%)"
                  : "rgba(241,245,249,0.7)",
              }}
            >
              <button
                onClick={() => onNavigate("cameras")}
                className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-semibold hover:bg-white/5 transition text-left"
              >
                <img src="/icons/camera.svg" alt="" className="w-4 h-4 shrink-0" />
                <span className="truncate">Live Wall</span>
              </button>
              <button
                onClick={() => onNavigate("zones")}
                className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-semibold hover:bg-white/5 transition text-left"
              >
                <Layers className="w-4 h-4 text-[#60a5fa] shrink-0" />
                <span className="truncate">Zones</span>
              </button>
              <button
                onClick={() => onNavigate("atzri")}
                className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-semibold hover:bg-white/5 transition text-left"
              >
                <img src="/icons/atzri.svg" alt="" className="w-4 h-4 shrink-0" />
                <span className="truncate">ATZRI</span>
              </button>
              <button
                onClick={() => onNavigate("analytics")}
                className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-semibold hover:bg-white/5 transition text-left"
              >
                <BarChart3 className="w-4 h-4 text-[#a855f7] shrink-0" />
                <span className="truncate">Analytics</span>
              </button>
            </div>
          </div>
        </div>

        {/* Row 1 Right: 3-col Circular KPI Widget */}
        <div className={`${cardCls} col-span-12 md:col-span-6 lg:col-span-3 order-2 lg:order-3 flex flex-col items-center justify-between`}>
          <div className="w-full flex items-center justify-between">
            <span className="aegis-label">ATZRI Peak</span>
            <span className="text-[10px] font-mono-data text-[#a855f7] font-bold">ATZRI</span>
          </div>

          <div className="relative flex items-center justify-center my-2">
            <svg className="w-32 h-32 -rotate-90" viewBox="0 0 128 128">
              <circle
                cx="64"
                cy="64"
                r={radius}
                fill="none"
                stroke={darkMode ? "rgba(255,255,255,0.06)" : "rgba(15,23,42,0.08)"}
                strokeWidth="12"
              />
              <circle
                cx="64"
                cy="64"
                r={radius}
                fill="none"
                stroke={atzriStrokeColor}
                strokeWidth="12"
                strokeLinecap="round"
                strokeDasharray={circumference}
                strokeDashoffset={strokeDashoffset}
                className="transition-all duration-1000 ease-out"
              />
            </svg>
            <div className="absolute inset-0 flex flex-col items-center justify-center">
              <span className={`text-[30px] leading-none font-black font-mono-data ${headText}`}>
                {telemetryReady && hasZoneAtzri ? `${peakAtzriScore}` : "--"}
              </span>
              <span className="text-[8px] uppercase tracking-tighter text-gray-400 mt-1 font-bold">
                {!telemetryReady ? "Awaiting" : hasZoneAtzri ? peakAtzriLevel : "No Zones"}
              </span>
            </div>
          </div>

          <div className={`text-[11px] font-mono-data ${subText}`}>
            {!telemetryReady
              ? "Awaiting live telemetry..."
              : !hasZoneAtzri
              ? "No active monitored zones"
              : activeAlerts === 0
              ? `Peak zone risk: ${peakAtzriLevel}`
              : `${activeAlerts} active alert(s) · ${peakAtzriLevel}`}
          </div>
        </div>

        {/* Row 2 Left: 6-col Ranked Zone Density (Glass-Bar Data Rows) */}
        <div className={`${cardCls} col-span-12 lg:col-span-6 order-4 space-y-3`}>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Activity className="w-4 h-4 text-[#60a5fa]" />
              <span className="aegis-label">Zone Density Ranking</span>
            </div>
            <button
              onClick={() => {
                setRefreshTick((t) => t + 1);
                onRefreshLive?.();
              }}
              aria-label="Refresh density ranking"
              className="p-1.5 rounded-lg hover:bg-white/5 text-gray-400 hover:text-white transition-transform duration-500 hover:rotate-180"
            >
              <RefreshCw className="w-3.5 h-3.5" />
            </button>
          </div>

          {zones.length === 0 ? (
            <div className={`rounded-xl border border-dashed ${darkMode ? "border-white/10" : "border-slate-300"} p-6 text-center text-xs ${subText}`}>
              No active zones yet. Draw polygons in <strong>Zones &amp; Counting</strong> or start a camera in <strong>Live Monitoring</strong>.
            </div>
          ) : (
            <div className="divide-y divide-white/[0.04]">
              {zones.slice(0, 6).map((z) => {
                const pct = Math.min(100, Math.round(((z.occupancy || 0) / maxZoneCount) * 100));
                return (
                  <div key={z.zone_id} className="aegis-row flex items-center gap-4 px-2 py-2 rounded-lg">
                    <span className={`w-[110px] shrink-0 truncate font-mono-data text-[11px] ${darkMode ? "text-[#e5e7eb]" : "text-slate-700"}`}>
                      {z.name}
                    </span>
                    <div className="flex-1 h-[10px] rounded-full bg-white/[0.03] overflow-hidden">
                      <div className="h-full rounded-full aegis-bar" style={{ width: `${Math.max(6, pct)}%` }} />
                    </div>
                    <span className={`w-[30px] shrink-0 text-right font-mono-data text-[11px] font-bold ${headText}`}>
                      {z.occupancy ?? 0}
                    </span>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Row 2 Right: 6-col Recent Alerts Feed */}
        <div className={`${cardCls} col-span-12 lg:col-span-6 order-5 space-y-3`}>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-[#ef4444]" />
              <span className="aegis-label">Recent Alerts</span>
            </div>
            <button onClick={() => onNavigate("alerts")} className="text-[11px] font-semibold text-[#60a5fa] hover:underline">
              Alert Centre →
            </button>
          </div>

          {recentAlerts.length === 0 ? (
            <div className="aegis-row rounded-xl px-3 py-5 text-center text-xs text-gray-400">
              No active overcrowding or zone alerts recorded.
            </div>
          ) : (
            <div className="space-y-1.5">
              {recentAlerts.map((a) => (
                <div key={a.id} className="aegis-row rounded-lg px-3 py-2.5 flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <span
                      className="aegis-pulse inline-block shrink-0"
                      style={{ backgroundColor: "#ef4444", color: "#ef4444" }}
                    />
                    <span className={`text-xs truncate ${headText}`}>{a.explanation}</span>
                  </div>
                  <span className="font-mono-data text-[10px] uppercase text-[#ef4444] font-bold shrink-0">
                    {a.severity}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
