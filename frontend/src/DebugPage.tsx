import { useEffect, useState } from "react";
import { CheckCircle2, XCircle, Activity, ArrowLeft, Smartphone, Usb } from "lucide-react";

interface PipelineDebug {
  video_opened: { ok: boolean; detail: string; last_error: string };
  detections: { ok: boolean; count: number; fps?: number; latency_ms?: number; boxes: Array<{ track_id: number; bbox: number[]; confidence: number }>; last_error: string };
  redis: { ok: boolean; mode: string; messages: number; last_error: string };
  websocket: { ok: boolean; active_clients: number; last_pushed_at: string; last_error: string };
  usb_camera?: { ok: boolean; configured: number; last_error: string };
  pairing_diagnostics?: {
    token_created: boolean;
    qr_url: string;
    phone_page_opened: boolean;
    permissions_granted: boolean;
    first_frame_received: boolean;
    gps_received: boolean;
    last_error: string;
  };
}

export function DebugPage({ token }: { token: string }) {
  const [data, setData] = useState<PipelineDebug | null>(null);
  const [wsConnected, setWsConnected] = useState(false);
  const [wsError, setWsError] = useState("");
  const [rxCount, setRxCount] = useState(0);
  const [lastRxAt, setLastRxAt] = useState("");

  useEffect(() => {
    fetch("/api/v1/debug/pipeline", {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((r) => {
        if (r.status === 403) throw new Error("Administrator privileges required (HTTP 403)");
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((d: PipelineDebug) => setData(d))
      .catch((e) => setWsError(String(e)));

    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${window.location.host}/ws/debug?token=${encodeURIComponent(token)}`);
    ws.onopen = () => {
      setWsConnected(true);
      setWsError("");
    };
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.type === "debug.update" && msg.payload) {
          setData(msg.payload);
          setRxCount((c) => c + 1);
          setLastRxAt(new Date().toLocaleTimeString());
        }
      } catch (e) {
        setWsError(String(e));
      }
    };
    ws.onerror = () => {
      setWsConnected(false);
      setWsError("WebSocket connection error");
    };
    ws.onclose = () => setWsConnected(false);
    return () => ws.close();
  }, []);

  const stages = [
    {
      name: "1. Video Opened",
      ok: Boolean(data?.video_opened.ok),
      detail: data?.video_opened.detail || "Checking...",
      err: data?.video_opened.last_error || "",
    },
    {
      name: "2. Detections (YOLO + ByteTrack)",
      ok: Boolean(data?.detections.ok),
      detail: data
        ? `${data.detections.count} people detected (${data.detections.boxes.length} boxes) · FPS: ${data.detections.fps ?? 0} · Latency: ${data.detections.latency_ms ?? 0} ms`
        : "Checking...",
      err: data?.detections.last_error || "",
    },
    {
      name: "3. Redis / Event Bus Messages",
      ok: Boolean(data?.redis.ok),
      detail: data ? `Mode: ${data.redis.mode} · Messages: ${data.redis.messages}` : "Checking...",
      err: data?.redis.last_error || "",
    },
    {
      name: "4. WebSocket Connected",
      ok: wsConnected,
      detail: wsConnected ? `Connected (${data?.websocket.active_clients ?? 1} active client)` : "Disconnected",
      err: wsError || data?.websocket.last_error || "",
    },
    {
      name: "5. Frontend Receiving",
      ok: rxCount > 0,
      detail: rxCount > 0 ? `Receiving live frames (${rxCount} updates, last at ${lastRxAt})` : "Waiting for first WebSocket frame...",
      err: rxCount > 0 ? "" : "No messages received yet",
    },
  ];

  const pd = data?.pairing_diagnostics;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 p-6">
      <div className="max-w-3xl mx-auto space-y-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Activity className="w-6 h-6 text-emerald-400" />
            <div>
              <h1 className="text-xl font-semibold text-white">Crowd Monitoring Pipeline Debug</h1>
              <p className="text-xs text-slate-400">End-to-end thin slice: source &gt; vision &gt; bus &gt; backend &gt; WebSocket &gt; browser</p>
            </div>
          </div>
          <a href="/" className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800">
            <ArrowLeft className="w-3.5 h-3.5" /> Back to Dashboard
          </a>
        </div>

        <div className="space-y-3">
          {stages.map((s) => (
            <div key={s.name} className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 flex items-start justify-between gap-4">
              <div className="space-y-1">
                <div className="text-sm font-semibold text-white">{s.name}</div>
                <div className="text-xs text-slate-300">{s.detail}</div>
                {s.err && <div className="text-xs text-amber-300">Last note/error: {s.err}</div>}
              </div>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold shrink-0 ${
                  s.ok ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40" : "bg-rose-500/20 text-rose-300 border border-rose-500/40"
                }`}
              >
                {s.ok ? <CheckCircle2 className="w-3.5 h-3.5" /> : <XCircle className="w-3.5 h-3.5" />}
                {s.ok ? "GREEN" : "RED"}
              </span>
            </div>
          ))}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-2">
          <div className="flex items-center justify-between">
            <div className="text-sm font-semibold text-white flex items-center gap-2">
              <Usb className="w-4 h-4 text-sky-400" /> USB Camera Status
            </div>
            <span className={`text-xs font-semibold px-2.5 py-0.5 rounded-full ${data?.usb_camera?.ok ? "bg-emerald-500/20 text-emerald-300" : "bg-slate-800 text-slate-300"}`}>
              {data?.usb_camera?.ok ? "ONLINE" : `${data?.usb_camera?.configured ?? 0} configured`}
            </span>
          </div>
          {data?.usb_camera?.last_error && <div className="text-xs text-amber-300">{data.usb_camera.last_error}</div>}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3">
          <div className="text-sm font-semibold text-white flex items-center gap-2">
            <Smartphone className="w-4 h-4 text-sky-400" /> Phone Pairing Diagnostics
          </div>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-2 text-xs">
            {[
              ["Token Created", pd?.token_created],
              ["Phone Page Opened", pd?.phone_page_opened],
              ["Permissions Granted", pd?.permissions_granted],
              ["First Frame Received", pd?.first_frame_received],
              ["GPS Received", pd?.gps_received],
            ].map(([label, ok]) => (
              <div key={String(label)} className="rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 flex items-center justify-between">
                <span className="text-slate-300">{label}</span>
                <span className={ok ? "text-emerald-400 font-semibold" : "text-rose-400 font-semibold"}>{ok ? "GREEN" : "RED"}</span>
              </div>
            ))}
          </div>
          {pd?.qr_url && <div className="text-xs text-slate-400 truncate">QR URL: <code className="text-sky-300">{pd.qr_url}</code></div>}
          {pd?.last_error && <div className="text-xs text-amber-300">Last pairing error: {pd.last_error}</div>}
        </div>

        {data?.detections.boxes && data.detections.boxes.length > 0 && (
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <div className="text-xs font-semibold text-slate-300 mb-2">Latest Bounding Boxes</div>
            <pre className="text-[11px] text-emerald-300 overflow-x-auto">{JSON.stringify(data.detections.boxes, null, 2)}</pre>
          </div>
        )}
      </div>
    </div>
  );
}
