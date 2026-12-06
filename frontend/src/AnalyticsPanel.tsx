import { useEffect, useState } from "react";
import { BarChart3, Download, Navigation, TrendingUp, Map } from "lucide-react";

interface HeatmapPoint {
  camera_id: string;
  name: string;
  x: number;
  y: number;
  gps_lat: number | null;
  gps_lng: number | null;
  occupancy: number;
  intensity: number;
}

interface Prediction {
  horizon_min: number;
  current_occupancy: number;
  predicted_occupancy: number;
  confidence: number;
  trend: string;
}

interface ExitRank {
  zone_id: string;
  name: string;
  occupancy: number;
  density_sqm: number;
  recommended: boolean;
}

export function AnalyticsPanel({ token, activeVenueId = "" }: { token: string; activeVenueId?: string }) {
  const [peak, setPeak] = useState(0);
  const [totalIncidents, setTotalIncidents] = useState(0);
  const [series, setSeries] = useState<Array<{ occupancy: number }>>([]);
  const [heat, setHeat] = useState<HeatmapPoint[]>([]);
  const [pred, setPred] = useState<Prediction | null>(null);
  const [exits, setExits] = useState<ExitRank[]>([]);
  const [eventMode, setEventMode] = useState("normal");
  const [lastUpdated, setLastUpdated] = useState<string>("");

  const authHeaders = { Authorization: `Bearer ${token}` };

  async function refresh() {
    const vq = activeVenueId ? `?venue_id=${encodeURIComponent(activeVenueId)}` : "";
    const [oRes, hRes, pRes, eRes, sRes] = await Promise.all([
      fetch(`/api/v1/analytics/overview${vq}`, { headers: authHeaders }),
      fetch(`/api/v1/analytics/heatmap${vq}`, { headers: authHeaders }),
      fetch(`/api/v1/analytics/prediction?horizon_min=20${activeVenueId ? `&venue_id=${encodeURIComponent(activeVenueId)}` : ""}`, { headers: authHeaders }),
      fetch(`/api/v1/analytics/evacuation${vq}`, { headers: authHeaders }),
      fetch("/api/v1/settings", { headers: authHeaders }),
    ]);
    if (oRes.ok) {
      const o = await oRes.json();
      setPeak(o.peak_occupancy || 0);
      setTotalIncidents(o.total_incidents || 0);
      setSeries(o.series || []);
    }
    if (hRes.ok) setHeat((await hRes.json()).points || []);
    if (pRes.ok) setPred(await pRes.json());
    if (eRes.ok) setExits((await eRes.json()).exits || []);
    if (sRes.ok) setEventMode((await sRes.json()).event_mode || "normal");
    setLastUpdated(new Date().toLocaleTimeString());
  }

  useEffect(() => {
    refresh();
    const t = window.setInterval(() => {
      if (!document.hidden) refresh();
    }, 30000);
    return () => window.clearInterval(t);
  }, [token, activeVenueId]);

  async function changeEventMode(mode: string) {
    setEventMode(mode);
    await fetch("/api/v1/settings", {
      method: "PUT",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ event_mode: mode }),
    });
  }

  async function downloadExport(fmt: "csv" | "pdf") {
    const vq = activeVenueId ? `?venue_id=${encodeURIComponent(activeVenueId)}` : "";
    const res = await fetch(`/api/v1/exports/${fmt}${vq}`, { headers: authHeaders });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `crowdsafety-export.${fmt}`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const maxSeries = Math.max(1, ...series.map((s) => s.occupancy));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="flex items-center gap-3 text-xs">
          <span className="font-semibold text-white">Event Mode Preset:</span>
          {(["normal", "match", "exam", "festival"] as const).map((m) => (
            <button
              key={m}
              onClick={() => changeEventMode(m)}
              className={`px-3 py-1 rounded-lg capitalize border ${eventMode === m ? "border-emerald-500 bg-emerald-500/20 text-emerald-300" : "border-slate-700 text-slate-300"}`}
            >
              {m}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2 text-xs">
          {lastUpdated && <span className="text-slate-400 font-mono">Updated: {lastUpdated}</span>}
          <button onClick={refresh} className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-slate-200 hover:bg-slate-800">
            Refresh
          </button>
          <button onClick={() => downloadExport("csv")} className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-slate-200 hover:bg-slate-800">
            <Download className="w-3.5 h-3.5" /> Export CSV
          </button>
          <button onClick={() => downloadExport("pdf")} className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-slate-200 hover:bg-slate-800">
            <Download className="w-3.5 h-3.5 text-sky-400" /> Export PDF
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center gap-2 text-xs text-slate-400 mb-1">
            <BarChart3 className="w-4 h-4 text-sky-400" /> Peak Occupancy (24h)
          </div>
          <div className="text-2xl font-semibold text-white">{peak}</div>
          <div className="text-xs text-slate-400 mt-1">Incidents in window: {totalIncidents}</div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center gap-2 text-xs text-slate-400 mb-1">
            <TrendingUp className="w-4 h-4 text-amber-400" /> Congestion Forecast (+{pred?.horizon_min ?? 20}m)
          </div>
          <div className="text-2xl font-semibold text-white">{pred?.predicted_occupancy ?? 0} ppl</div>
          <div className="text-xs text-slate-400 mt-1">
            Trend: <strong className="text-amber-300">{pred?.trend ?? "stable"}</strong> · Confidence: {Math.round((pred?.confidence ?? 0.5) * 100)}%
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center gap-2 text-xs text-slate-400 mb-1">
            <Navigation className="w-4 h-4 text-emerald-400" /> Evacuation Suggestion
          </div>
          {exits.length > 0 ? (
            <>
              <div className="text-lg font-semibold text-emerald-300">{exits[0].name}</div>
              <div className="text-xs text-slate-400 mt-1">Least crowded ({exits[0].occupancy} ppl · {exits[0].density_sqm.toFixed(2)}/m²)</div>
            </>
          ) : (
            <div className="text-xs text-slate-400 mt-2">Configure zones to rank exits.</div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <Map className="w-4 h-4 text-emerald-400" /> Venue Floor Plan & Live Heatmap
          </h3>
          <div className="relative h-64 rounded-lg border border-slate-800 bg-slate-950 overflow-hidden">
            <svg viewBox="0 0 100 100" className="w-full h-full">
              <rect x="4" y="4" width="92" height="92" fill="none" stroke="#1e293b" strokeWidth="0.6" strokeDasharray="2 2" />
              {heat.map((p) => {
                const cx = p.x * 100;
                const cy = p.y * 100;
                const r = 6 + p.intensity * 12;
                return (
                  <g key={p.camera_id}>
                    <circle cx={cx} cy={cy} r={r} fill={p.intensity > 0.6 ? "rgba(239,68,68,0.35)" : "rgba(16,185,129,0.3)"} />
                    <circle cx={cx} cy={cy} r="2.2" fill="#38bdf8" />
                    <text x={cx + 3} y={cy + 1} fill="#e2e8f0" fontSize="3.5">{p.name} ({p.occupancy})</text>
                  </g>
                );
              })}
            </svg>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
          <h3 className="text-sm font-semibold text-white">Occupancy Trend</h3>
          <div className="h-64 rounded-lg border border-slate-800 bg-slate-950 p-4 flex items-end gap-1">
            {series.length > 0 ? (
              series.map((s, idx) => (
                <div
                  key={idx}
                  style={{ height: `${Math.max(8, (s.occupancy / maxSeries) * 100)}%` }}
                  className="flex-1 bg-emerald-500/70 rounded-t"
                  title={`Occupancy: ${s.occupancy}`}
                />
              ))
            ) : (
              <div className="w-full h-full flex items-center justify-center text-xs text-slate-500">
                Trend bars populate as live snapshots accumulate.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
