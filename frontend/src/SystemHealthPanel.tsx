import { useEffect, useState } from "react";
import { Activity, Cpu, HardDrive, RefreshCw, Server, Video } from "lucide-react";

interface WorkerHealth {
  camera_id: string;
  status: string;
  fps: number;
  latency_ms: number;
  p95_inference_ms?: number;
  tracks_count: number;
  dropped_frames?: number;
  adaptive_skipped_frames?: number;
  capture_failed_frames?: number;
  stale_frames_dropped?: number;
  queue_overflow_drops?: number;
  scheduler_timeouts?: number;
  queue_depth?: number;
  degraded_processing?: boolean;
  last_inference_at?: string;
  blur_score?: number;
  last_error: string;
}

interface HealthPayload {
  status: string;
  system_state: string;
  uptime_seconds: number;
  cpu_percent: number;
  memory_percent: number;
  db?: string;
  cameras: { total: number; online: number; degraded: number; offline: number };
  workers: WorkerHealth[];
  api_metrics?: {
    total_requests: number;
    error_rate_pct: number;
    latency_p50_ms: number;
    latency_p95_ms: number;
    latency_p99_ms: number;
    recent_errors: Array<{ timestamp: string; request_id: string; method: string; path: string; status_code: number }>;
  };
  cache?: { entries: number; hit_rate_pct: number; hits: number; misses: number };
  job_queue?: { queued: number; running: number; completed: number; dead_letter_count: number };
  scheduler?: {
    max_concurrent_inferences: number;
    active_inferences?: number;
    registered_cameras: number;
    degraded_cameras: number;
    cpu_percent: number;
    scheduler_timeouts?: number;
    saturation_events?: number;
    saturated?: boolean;
  };
  websocket?: { active_clients: number; last_pushed_at: string; last_error: string };
}

export function SystemHealthPanel({ token }: { token: string }) {
  const [data, setData] = useState<HealthPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function refresh(signal?: AbortSignal) {
    setLoading(true);
    try {
      const res = await fetch("/api/v1/health", {
        headers: { Authorization: `Bearer ${token}` },
        signal,
      });
      if (res.ok) {
        setData(await res.json());
        setErrorMsg(null);
      } else {
        setErrorMsg(`Health check failed (HTTP ${res.status})`);
      }
    } catch (err) {
      if ((err as { name?: string })?.name !== "AbortError") {
        setErrorMsg("Unable to reach system health endpoint");
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    refresh(controller.signal);
    const timer = setInterval(() => {
      if (!document.hidden) refresh(controller.signal);
    }, 5000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [token]);

  async function restartWorker(cameraId: string) {
    try {
      const res = await fetch(`/api/v1/workers/${cameraId}/restart`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) setErrorMsg(`Worker restart failed (HTTP ${res.status})`);
      await refresh();
    } catch {
      setErrorMsg("Network error while restarting worker");
    }
  }

  const stateBadge =
    data?.system_state === "LOW CROWD RISK"
      ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/40"
      : data?.system_state === "HIGH CROWD RISK"
      ? "bg-rose-500/15 text-rose-300 border-rose-500/40"
      : "bg-amber-500/15 text-amber-300 border-amber-500/40";

  return (
    <div className="space-y-6">
      {errorMsg && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-200 flex items-center justify-between">
          <span>{errorMsg}</span>
          <button type="button" onClick={() => setErrorMsg(null)} className="underline">Dismiss</button>
        </div>
      )}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Server className="w-5 h-5 text-sky-400" />
          <div>
            <h2 className="text-sm font-semibold text-white">System Health &amp; Worker Diagnostics</h2>
            <p className="text-xs text-slate-400">Live backend telemetry, CPU/memory load, and stream worker health</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          {data && (
            <span className={`text-xs font-semibold px-3 py-1 rounded-full border ${stateBadge}`}>
              {data.system_state}
            </span>
          )}
          <button
            type="button"
            onClick={() => refresh()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 hover:bg-slate-800 px-3 py-1.5 text-xs text-slate-200"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <Cpu className="w-4 h-4 text-sky-400" /> CPU Utilization
          </div>
          <div className="text-2xl font-bold text-white mt-2">{data ? `${data.cpu_percent}%` : "—"}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <HardDrive className="w-4 h-4 text-emerald-400" /> Memory Usage
          </div>
          <div className="text-2xl font-bold text-white mt-2">{data ? `${data.memory_percent}%` : "—"}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <Video className="w-4 h-4 text-amber-400" /> Cameras Online
          </div>
          <div className="text-2xl font-bold text-white mt-2">
            {data ? `${data.cameras.online} / ${data.cameras.total}` : "—"}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <Activity className="w-4 h-4 text-purple-400" /> Backend Uptime
          </div>
          <div className="text-2xl font-bold text-white mt-2">
            {data ? `${Math.round(data.uptime_seconds)}s` : "—"}
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-white">
            Active Vision Workers ({data?.workers.length ?? 0})
          </h3>
          {data?.scheduler && (
            <span className="text-[11px] font-mono text-slate-400">
              Scheduler: max {data.scheduler.max_concurrent_inferences} concurrent · {data.scheduler.active_inferences ?? 0} active · {data.scheduler.degraded_cameras} adaptive-degraded · {data.scheduler.scheduler_timeouts ?? 0} timeouts
            </span>
          )}
        </div>
        {!data || data.workers.length === 0 ? (
          <p className="text-xs text-slate-400">No active camera workers running.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-3">Camera ID</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">FPS</th>
                  <th className="py-2 pr-3">Latency / p95</th>
                  <th className="py-2 pr-3">Tracks</th>
                  <th className="py-2 pr-3">Drops / Skips / Q</th>
                  <th className="py-2 pr-3">Last Error</th>
                  <th className="py-2 pr-3">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {data.workers.map((w) => (
                  <tr key={w.camera_id} className="text-slate-200">
                    <td className="py-2.5 pr-3 font-mono text-[11px]">{w.camera_id.slice(0, 8)}…</td>
                    <td className="py-2.5 pr-3">
                      <span
                        className={`uppercase text-[10px] font-semibold px-2 py-0.5 rounded ${
                          w.status === "online"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : w.status === "degraded"
                            ? "bg-amber-500/15 text-amber-300"
                            : "bg-rose-500/15 text-rose-300"
                        }`}
                      >
                        {w.status}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3">
                      {w.fps}
                      {w.degraded_processing && (
                        <span className="ml-1.5 rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-300">ADAPTIVE</span>
                      )}
                    </td>
                    <td className="py-2.5 pr-3">{w.latency_ms} ms {w.p95_inference_ms ? `(p95 ${w.p95_inference_ms})` : ""}</td>
                    <td className="py-2.5 pr-3">{w.tracks_count}</td>
                    <td className="py-2.5 pr-3 font-mono text-[11px]">
                      drop:{w.dropped_frames ?? 0} (cap:{w.capture_failed_frames ?? 0} ovf:{w.queue_overflow_drops ?? 0}) · skip:{w.adaptive_skipped_frames ?? 0} · q:{w.queue_depth ?? 0}
                    </td>
                    <td className="py-2.5 pr-3 text-amber-300">{w.last_error || "—"}</td>
                    <td className="py-2.5 pr-3">
                      <button
                        type="button"
                        onClick={() => restartWorker(w.camera_id)}
                        className="rounded border border-slate-700 px-2 py-0.5 text-[11px] text-slate-200 hover:bg-slate-800"
                      >
                        Restart
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Phase 5: Infrastructure, API Latency, Cache, Queue & WebSocket Telemetry */}
      {data && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs space-y-1">
            <div className="text-slate-400">API Latency (p50 / p95 / p99)</div>
            <div className="text-sm font-bold text-white">
              {data.api_metrics ? `${data.api_metrics.latency_p50_ms} / ${data.api_metrics.latency_p95_ms} / ${data.api_metrics.latency_p99_ms} ms` : "—"}
            </div>
            <div className="text-[11px] text-slate-400">
              Requests: {data.api_metrics?.total_requests ?? 0} · Errors: {data.api_metrics?.error_rate_pct ?? 0}%
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs space-y-1">
            <div className="text-slate-400">Database &amp; WebSockets</div>
            <div className="text-sm font-bold text-emerald-300 uppercase">DB {data.db ?? "up"} · WS {data.websocket?.active_clients ?? 0}</div>
            <div className="text-[11px] text-slate-400">Last WS push: {data.websocket?.last_pushed_at ? "Active" : "Idle"}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs space-y-1">
            <div className="text-slate-400">Scoped Cache</div>
            <div className="text-sm font-bold text-sky-300">{data.cache?.hit_rate_pct ?? 0}% Hit Rate</div>
            <div className="text-[11px] text-slate-400">Entries: {data.cache?.entries ?? 0} (H:{data.cache?.hits ?? 0} M:{data.cache?.misses ?? 0})</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs space-y-1">
            <div className="text-slate-400">Background Job Queue</div>
            <div className="text-sm font-bold text-white">
              {data.job_queue ? `${data.job_queue.completed} Done / ${data.job_queue.running} Running` : "—"}
            </div>
            <div className="text-[11px] text-amber-300">Dead Letters: {data.job_queue?.dead_letter_count ?? 0}</div>
          </div>
        </div>
      )}
    </div>
  );
}
