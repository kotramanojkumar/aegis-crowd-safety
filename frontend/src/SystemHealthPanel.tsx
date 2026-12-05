import { useEffect, useState } from "react";
import { Activity, Cpu, HardDrive, RefreshCw, Server, Video } from "lucide-react";

interface WorkerHealth {
  camera_id: string;
  status: string;
  fps: number;
  latency_ms: number;
  tracks_count: number;
  dropped_frames?: number;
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
  websocket?: { active_clients: number; last_pushed_at: string; last_error: string };
}

export function SystemHealthPanel({ token }: { token: string }) {
  const [data, setData] = useState<HealthPayload | null>(null);
  const [loading, setLoading] = useState(false);

  async function refresh() {
    setLoading(true);
    try {
      const res = await fetch("/api/v1/health", {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) setData(await res.json());
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 5000);
    return () => clearInterval(timer);
  }, [token]);

  async function restartWorker(cameraId: string) {
    await fetch(`/api/v1/workers/${cameraId}/restart`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    });
    await refresh();
  }

  const stateBadge =
    data?.system_state === "LOW CROWD RISK"
      ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/40"
      : data?.system_state === "HIGH CROWD RISK"
      ? "bg-rose-500/15 text-rose-300 border-rose-500/40"
      : "bg-amber-500/15 text-amber-300 border-amber-500/40";

  return (
    <div className="space-y-6">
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
            onClick={refresh}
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
        <h3 className="text-sm font-semibold text-white">
          Active Vision Workers ({data?.workers.length ?? 0})
        </h3>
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
                  <th className="py-2 pr-3">Latency</th>
                  <th className="py-2 pr-3">Tracks</th>
                  <th className="py-2 pr-3">Dropped Frames</th>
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
                    <td className="py-2.5 pr-3">{w.fps}</td>
                    <td className="py-2.5 pr-3">{w.latency_ms} ms</td>
                    <td className="py-2.5 pr-3">{w.tracks_count}</td>
                    <td className="py-2.5 pr-3">{w.dropped_frames ?? 0}</td>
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
