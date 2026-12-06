import { useEffect, useState } from "react";
import { BrainCircuit, TrendingUp, TrendingDown, Minus, Cpu, AlertTriangle, CheckCircle2 } from "lucide-react";
import type { LiveTelemetry } from "./ZonesPanel";

export interface ATZRIZoneTelemetry {
  camera_id?: string;
  zone_id: string;
  name: string;
  zone_type?: string;
  occupancy: number;
  density_sqm: number | null;
  motion_magnitude?: number;
  flow_inconsistency?: number;
  atzri_score?: number;
  atzri_level?: string;
  atzri_trend?: string;
  atzri_reasons?: string[];
  atzri_components?: Record<string, number>;
  camera_score?: number;
  env_contribution?: number;
  env_status?: string;
  env_quality?: number;
  reliability?: number;
}

export function ATZRIPanel({ live, token, activeVenueId = "" }: { live: LiveTelemetry | null; token?: string; activeVenueId?: string }) {
  const zones = (live?.zones || []) as ATZRIZoneTelemetry[];
  const [modelsSummary, setModelsSummary] = useState<{ cpu_percent: number; process_ram_mb: number; models: Array<{ model_id: string; version: string; runtime: string; status: string; mean_latency_ms: number; p95_latency_ms: number }> } | null>(null);
  const [zoneIntel, setZoneIntel] = useState<Array<{
    zone_id: string;
    name: string;
    prediction: { horizons: Array<{ horizon_min: number; predicted_occupancy: number; congestion_probability: number; confidence: number }> };
    anomaly: { anomaly_detected: boolean; anomaly_score: number; anomaly_type: string; verification?: { decision: string } | null };
    atzri_v2: { score: number; level: string; confidence: number; camera_quality: string; predictive_boost: number; anomaly_boost: number };
  }>>([]);
  const [intelError, setIntelError] = useState<string | null>(null);
  const [lastUpdatedAt, setLastUpdatedAt] = useState<string | null>(null);

  async function loadAiIntel(signal?: AbortSignal) {
    if (!token) return;
    const h = { Authorization: `Bearer ${token}` };
    const vq = activeVenueId ? `?venue_id=${encodeURIComponent(activeVenueId)}` : "";
    try {
      const [mRes, zRes] = await Promise.all([
        fetch("/api/v1/ai/models", { headers: h, signal }),
        fetch(`/api/v1/ai/zones/intelligence${vq}`, { headers: h, signal }),
      ]);
      if (!mRes.ok || !zRes.ok) {
        setIntelError("Predictive AI intelligence unavailable");
        return;
      }
      setModelsSummary(await mRes.json());
      setZoneIntel((await zRes.json()).zones || []);
      setIntelError(null);
      setLastUpdatedAt(new Date().toISOString());
    } catch (err) {
      if ((err as { name?: string })?.name !== "AbortError") {
        setIntelError("Unable to reach predictive AI service");
      }
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    loadAiIntel(controller.signal);
    const id = window.setInterval(() => {
      if (!document.hidden) loadAiIntel(controller.signal);
    }, 5000);
    return () => {
      controller.abort();
      clearInterval(id);
    };
  }, [token, activeVenueId]);

  async function verifyAnomaly(zoneId: string, decision: "confirmed" | "dismissed") {
    if (!token) return;
    try {
      const res = await fetch(`/api/v1/ai/anomalies/${zoneId}/verify`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({ decision, note: `Operator ${decision} from ATZRI AI panel` }),
      });
      if (!res.ok) {
        setIntelError(`Failed to ${decision} anomaly (HTTP ${res.status})`);
        return;
      }
      await loadAiIntel();
    } catch {
      setIntelError("Network error while verifying anomaly");
    }
  }

  return (
    <div className="space-y-6">
      {(intelError || lastUpdatedAt) && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs px-1">
          {intelError ? (
            <span className="text-rose-400">{intelError}</span>
          ) : (
            <span className="text-slate-400">Predictive intelligence refreshed: {new Date(lastUpdatedAt!).toLocaleTimeString()}</span>
          )}
        </div>
      )}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
        <div className="flex items-center gap-2">
          <BrainCircuit className="w-5 h-5 text-sky-400" />
          <h2 className="text-base font-semibold text-white">ATZRI — Adaptive Temporal Zone-Risk Intelligence</h2>
        </div>
      </div>

      {zones.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 p-10 text-center text-xs text-slate-400">
          No active zones streaming yet. Create a zone in <strong>Zones &amp; Counting</strong> and start a camera to see live ATZRI scores.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {zones.map((z) => {
            const hasScore = z.atzri_score !== undefined && z.atzri_score !== null;
            const score = hasScore ? z.atzri_score : null;
            const level = z.atzri_level ?? (hasScore ? "LOW" : "UNAVAILABLE");
            const badgeCls =
              level === "CRITICAL"
                ? "bg-rose-500/20 text-rose-300 border-rose-500/40"
                : level === "HIGH"
                ? "bg-orange-500/20 text-orange-300 border-orange-500/40"
                : level === "MODERATE"
                ? "bg-amber-500/20 text-amber-300 border-amber-500/40"
                : level === "UNAVAILABLE"
                ? "bg-slate-800 text-slate-300 border-slate-700"
                : "bg-emerald-500/20 text-emerald-300 border-emerald-500/40";

            return (
              <div key={z.zone_id} className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
                <div className="flex items-start justify-between">
                  <div>
                    <div className="text-sm font-semibold text-white">{z.name}</div>
                    <div className="text-[11px] uppercase text-slate-400">
                      {z.zone_type || "zone"} · Occ {z.occupancy} · Motion {z.motion_magnitude !== undefined ? z.motion_magnitude : "—"} · Flow Incons. {z.flow_inconsistency !== undefined ? z.flow_inconsistency : "—"}
                    </div>
                  </div>
                  <div className="text-right">
                    <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${badgeCls}`}>
                      {level} ({score !== null ? score : "—"})
                    </span>
                    <div className="text-[11px] text-slate-400 mt-1 flex items-center justify-end gap-1">
                      {z.atzri_trend === "rising" ? (
                        <TrendingUp className="w-3 h-3 text-rose-400" />
                      ) : z.atzri_trend === "falling" ? (
                        <TrendingDown className="w-3 h-3 text-emerald-400" />
                      ) : (
                        <Minus className="w-3 h-3 text-slate-400" />
                      )}
                      {z.atzri_trend ?? "insufficient_data"} · Reliability C={z.reliability !== undefined ? z.reliability : "—"}
                    </div>
                  </div>
                </div>

                {z.atzri_components && (
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                      <span>Camera Score: <strong className="text-white">{z.camera_score ?? score ?? "—"}</strong></span>
                      <span>
                        Env Boost: <strong className="text-amber-300">+{z.env_contribution ?? 0}</strong>{" "}
                        ({z.env_status ?? "missing"}, Q={z.env_quality ?? 0})
                      </span>
                    </div>
                    <div className="grid grid-cols-4 sm:grid-cols-8 gap-1 text-center text-[10px]">
                      {Object.entries(z.atzri_components).map(([k, v]) => (
                        <div key={k} className="rounded bg-slate-950 border border-slate-800 py-1.5">
                          <div className="text-slate-400 font-semibold">{k}</div>
                          <div className="text-sky-300">{typeof v === "number" ? v.toFixed(2) : "—"}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="space-y-1">
                  <div className="text-[11px] font-semibold text-slate-300">Reasons:</div>
                  <ul className="list-disc list-inside text-xs text-slate-300 space-y-0.5">
                    {(z.atzri_reasons && z.atzri_reasons.length > 0 ? z.atzri_reasons : ["No elevated risk factors reported"]).map((r, idx) => (
                      <li key={idx}>{r}</li>
                    ))}
                  </ul>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Phase 4: Multi-Model Registry & Predictive Congestion Intelligence */}
      {modelsSummary && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <Cpu className="w-4 h-4 text-emerald-400" /> AI Model Registry &amp; Runtime Health
            </h3>
            <span className="text-xs text-slate-400">
              CPU: <strong className="text-white">{modelsSummary.cpu_percent}%</strong> · RAM: <strong className="text-white">{modelsSummary.process_ram_mb} MB</strong>
            </span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-5 gap-2">
            {modelsSummary.models.map((m) => (
              <div key={m.model_id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5 text-xs space-y-1">
                <div className="font-semibold text-white truncate">{m.model_id}</div>
                <div className="text-[10px] text-slate-400">v{m.version} · {m.runtime}</div>
                <div className="flex items-center justify-between text-[10px]">
                  <span className="text-emerald-300 uppercase">{m.status}</span>
                  <span className="text-sky-300">{m.mean_latency_ms}ms (p95 {m.p95_latency_ms}ms)</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {zoneIntel.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
          <h3 className="text-sm font-semibold text-white">Predictive Congestion (1m / 3m / 5m) &amp; Anomaly Verification</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {zoneIntel.map((zi) => (
              <div key={zi.zone_id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3.5 text-xs space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-white">{zi.name}</span>
                  <span className="text-sky-300">
                    ATZRI v2: <strong>{zi.atzri_v2.score}</strong> ({zi.atzri_v2.level}, Conf {Math.round(zi.atzri_v2.confidence * 100)}%, Cam {zi.atzri_v2.camera_quality})
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-2">
                  {zi.prediction.horizons.map((h) => (
                    <div key={h.horizon_min} className="rounded bg-slate-900 border border-slate-800 p-2 text-center">
                      <div className="text-[10px] text-slate-400">+{h.horizon_min}m Horizon</div>
                      <div className="font-bold text-white">{h.predicted_occupancy} ppl</div>
                      <div className="text-[10px] text-amber-300">Prob {Math.round(h.congestion_probability * 100)}%</div>
                    </div>
                  ))}
                </div>
                {zi.anomaly.anomaly_detected && (
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-amber-500/40 bg-amber-500/10 px-2.5 py-1.5 text-[11px] text-amber-200">
                    <span className="flex items-center gap-1">
                      <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />
                      Anomaly: {zi.anomaly.anomaly_type} ({zi.anomaly.anomaly_score})
                    </span>
                    {zi.anomaly.verification ? (
                      <span className="inline-flex items-center gap-1 text-emerald-300 font-semibold uppercase">
                        <CheckCircle2 className="w-3 h-3" /> {zi.anomaly.verification.decision}
                      </span>
                    ) : (
                      <div className="flex gap-1.5">
                        <button onClick={() => verifyAnomaly(zi.zone_id, "confirmed")} className="rounded bg-amber-600 px-2 py-0.5 text-white">Confirm</button>
                        <button onClick={() => verifyAnomaly(zi.zone_id, "dismissed")} className="rounded border border-slate-600 px-2 py-0.5 text-slate-200">Dismiss</button>
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
