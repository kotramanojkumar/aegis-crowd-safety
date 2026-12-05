import { BrainCircuit, TrendingUp, TrendingDown, Minus } from "lucide-react";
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

export function ATZRIPanel({ live }: { live: LiveTelemetry | null }) {
  const zones = (live?.zones || []) as ATZRIZoneTelemetry[];

  return (
    <div className="space-y-6">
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
    </div>
  );
}
