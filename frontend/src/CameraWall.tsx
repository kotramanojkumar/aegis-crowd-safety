import { useEffect, useRef, useState } from "react";
import { Camera, Grid2x2, Grid3x3, Maximize2, Plus, Trash2, Eye, EyeOff, AlertTriangle } from "lucide-react";

export interface CameraItem {
  id: string;
  group_id?: string | null;
  name: string;
  source_type: "rtsp" | "http" | "onvif" | "webcam" | "file" | "mobile";
  source_uri_redacted: string;
  mount_type: string;
  floor_label: string;
  gps_lat?: number | null;
  gps_lng?: number | null;
  status: string;
  last_error?: string;
  fps: number;
  latency_ms: number;
  tracks_count: number;
}

interface OvercrowdAlert {
  id: string;
  explanation: string;
  measured_value: number;
  threshold_value: number;
  snapshot_key: string;
  created_at: string;
}

interface Props {
  token: string;
  activeVenueId?: string;
}

export function CameraWall({ token, activeVenueId = "" }: Props) {
  const [cameras, setCameras] = useState<CameraItem[]>([]);
  const [grid, setGrid] = useState<1 | 2 | 3>(2);
  const [fullscreenId, setFullscreenId] = useState<string | null>(null);
  const [showBoxes, setShowBoxes] = useState(true);
  const [blurFaces, setBlurFaces] = useState(false);

  const [name, setName] = useState("Demo Entrance");
  const [sourceType, setSourceType] = useState<"file" | "browser_cam" | "webcam" | "webcam_secondary" | "http" | "rtsp">("file");
  const [sourceUri, setSourceUri] = useState("samples/demo.mp4");
  const [floorLabel, setFloorLabel] = useState("Ground Floor");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [maxThreshold, setMaxThreshold] = useState<number>(10);
  const [thresholdInput, setThresholdInput] = useState<number>(10);
  const [alerts, setAlerts] = useState<OvercrowdAlert[]>([]);
  const [streamFailed, setStreamFailed] = useState<Record<string, boolean>>({});
  const [browserCamId, setBrowserCamId] = useState<string | null>(null);
  const browserStreamRef = useRef<MediaStream | null>(null);
  const browserWsRef = useRef<WebSocket | null>(null);
  const browserTimerRef = useRef<number | null>(null);
  const browserVideoRef = useRef<HTMLVideoElement | null>(null);
  const wasOverRef = useRef(false);

  function stopBrowserCamera() {
    if (browserTimerRef.current) {
      window.clearInterval(browserTimerRef.current);
      browserTimerRef.current = null;
    }
    if (browserWsRef.current) {
      browserWsRef.current.close();
      browserWsRef.current = null;
    }
    if (browserStreamRef.current) {
      browserStreamRef.current.getTracks().forEach((t) => t.stop());
      browserStreamRef.current = null;
    }
    setBrowserCamId(null);
  }

  useEffect(() => {
    return () => {
      stopBrowserCamera();
    };
  }, []);

  const authHeaders = { Authorization: `Bearer ${token}` };

  async function refresh() {
    const vq = activeVenueId ? `?venue_id=${encodeURIComponent(activeVenueId)}` : "";
    try {
      const [cRes, aRes] = await Promise.all([
        fetch(`/api/v1/cameras${vq}`, { headers: authHeaders }),
        fetch(`/api/v1/alerts${vq}`, { headers: authHeaders }),
      ]);
      if (cRes.ok) {
        const data = await cRes.json();
        const items: CameraItem[] = data.items || [];
        setCameras(items);
        setStreamFailed((prev) => {
          const next = { ...prev };
          for (const c of items) {
            if (c.status === "offline" || c.fps > 0) next[c.id] = false;
          }
          return next;
        });
      }
      if (aRes.ok) {
        const aData = await aRes.json();
        setAlerts((aData.items || []).slice(0, 10));
      }
    } catch {
      // keep last known state on transient network error
    }
  }

  function playAlertBeep() {
    try {
      const ctx = new AudioContext();
      const osc = ctx.createOscillator();
      osc.connect(ctx.destination);
      osc.frequency.value = 880;
      osc.start();
      setTimeout(() => {
        osc.stop();
        ctx.close().catch(() => {});
      }, 350);
    } catch {
      // AudioContext may be blocked before user gesture
    }
  }

  const totalOccupancy = cameras.reduce((acc, c) => acc + (c.tracks_count || 0), 0);
  const isOvercrowded = totalOccupancy > maxThreshold;

  useEffect(() => {
    if (isOvercrowded && !wasOverRef.current) {
      wasOverRef.current = true;
      playAlertBeep();
      const activeCam = cameras.find((c) => c.status === "online") || cameras[0];
      fetch("/api/v1/alerts/overcrowding", {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({
          camera_id: activeCam?.id || null,
          occupancy: totalOccupancy,
          threshold: maxThreshold,
        }),
      })
        .then((r) => (r.ok ? r.json() : null))
        .then((created) => {
          if (created) setAlerts((prev) => [created, ...prev].slice(0, 10));
        })
        .catch(() => {});
    } else if (!isOvercrowded) {
      wasOverRef.current = false;
    }
  }, [isOvercrowded, totalOccupancy, maxThreshold]);

  useEffect(() => {
    refresh();
    const timer = setInterval(() => {
      if (!document.hidden) refresh();
    }, 3000);
    return () => clearInterval(timer);
  }, [token]);

  async function startBrowserCamera() {
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      setMsg("Browser camera requires HTTPS (or localhost) and camera permissions.");
      return;
    }
    stopBrowserCamera();
    const media = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 960 }, height: { ideal: 540 } },
      audio: false,
    });
    const pairRes = await fetch("/api/v1/mobile/pair", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ public_base_url: window.location.origin }),
    });
    const pairData = await pairRes.json();
    if (!pairRes.ok) {
      media.getTracks().forEach((t) => t.stop());
      setMsg(pairData.detail || "Failed to initialize browser camera pairing.");
      return;
    }
    const connRes = await fetch("/api/v1/mobile/connect", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Pair ${pairData.pair_token}` },
      body: JSON.stringify({ device_name: name || "Browser Webcam" }),
    });
    const connData = await connRes.json();
    if (!connRes.ok) {
      media.getTracks().forEach((t) => t.stop());
      setMsg(connData.detail || "Failed to connect browser camera.");
      return;
    }

    const vid = document.createElement("video");
    vid.muted = true;
    vid.playsInline = true;
    vid.srcObject = media;
    await vid.play();
    browserVideoRef.current = vid;
    browserStreamRef.current = media;
    setBrowserCamId(connData.camera_id);

    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${window.location.host}/ws/mobile/${connData.camera_id}/ingest?token=${encodeURIComponent(connData.ingest_token)}`);
    ws.binaryType = "arraybuffer";
    browserWsRef.current = ws;

    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d");
    browserTimerRef.current = window.setInterval(() => {
      if (!ctx || ws.readyState !== WebSocket.OPEN || vid.videoWidth === 0) return;
      const w = 640;
      const h = Math.round((vid.videoHeight / vid.videoWidth) * w) || 360;
      canvas.width = w;
      canvas.height = h;
      ctx.drawImage(vid, 0, 0, w, h);
      canvas.toBlob(
        (blob) => {
          if (blob && ws.readyState === WebSocket.OPEN) {
            blob.arrayBuffer().then((buf) => ws.send(buf));
          }
        },
        "image/jpeg",
        0.7
      );
    }, 125);

    setMsg(`Streaming ${connData.camera_name} from this browser — live count active.`);
    await refresh();
  }

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      if (sourceType === "browser_cam") {
        await startBrowserCamera();
        return;
      }
      const res = await fetch("/api/v1/cameras", {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({
          name,
          source_type: sourceType === "webcam_secondary" ? "webcam" : sourceType,
          source_uri: sourceUri,
          floor_label: floorLabel,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setMsg(data.detail || "Failed to add camera");
      } else {
        setMsg(
          data.status === "online"
            ? `Added ${data.name} — live stream started.`
            : `Added ${data.name} (${data.status}${data.last_error ? `: ${data.last_error}` : ""}).`
        );
        await refresh();
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete(id: string) {
    try {
      if (browserCamId === id) {
        stopBrowserCamera();
      }
      await fetch(`/api/v1/cameras/${id}`, { method: "DELETE", headers: authHeaders });
      if (fullscreenId === id) setFullscreenId(null);
      await refresh();
    } catch {
      setMsg("Failed to delete camera");
    }
  }

  const visibleCameras = fullscreenId ? cameras.filter((c) => c.id === fullscreenId) : cameras;
  const gridCols = fullscreenId || grid === 1 ? "grid-cols-1" : grid === 2 ? "grid-cols-1 md:grid-cols-2" : "grid-cols-1 md:grid-cols-3";

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <h2 className="text-sm font-semibold text-white flex items-center gap-2">
            <Camera className="w-4 h-4 text-emerald-400" />
            Register Camera or Video Source
          </h2>
          <span className="inline-flex items-center rounded-lg border border-emerald-500/30 bg-emerald-950/40 px-3 py-1.5 text-[11px] text-emerald-300">
            Zero-Persistence Privacy Mode: live streams only (media uploads disabled)
          </span>
        </div>

        <form onSubmit={handleAdd} className="grid grid-cols-1 md:grid-cols-5 gap-3">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Camera Name"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            required
          />
          <select
            value={sourceType}
            onChange={(e) => {
              const v = e.target.value as "file" | "browser_cam" | "webcam" | "webcam_secondary" | "http" | "rtsp";
              setSourceType(v);
              if (!floorLabel.trim()) setFloorLabel("Ground Floor");
              if (v === "file") {
                setName("Demo Entrance");
                setSourceUri("samples/demo.mp4");
              } else if (v === "browser_cam") {
                setName("Browser Webcam");
                setSourceUri("browser://camera");
              } else if (v === "webcam") {
                setName("Built-in Webcam");
                setSourceUri("0");
              } else if (v === "webcam_secondary") {
                setName("USB Secondary Camera");
                setSourceUri("1");
              } else if (v === "http") {
                setName("IP Webcam Feed");
                setSourceUri("http://192.168.1.10:8080/video");
              } else if (v === "rtsp") {
                setName("RTSP CCTV Camera");
                setSourceUri("rtsp://admin:password@192.168.1.50:554/stream1");
              }
            }}
            aria-label="Camera Source Type"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="file">Local Sample Video</option>
            <option value="browser_cam">Browser Webcam (This Device)</option>
            <option value="webcam">USB Webcam (Server)</option>
            <option value="webcam_secondary">USB Webcam (Secondary Server)</option>
            <option value="http">HTTP / IP Webcam</option>
            <option value="rtsp">RTSP / ONVIF Stream</option>
          </select>
          <input
            value={sourceUri}
            onChange={(e) => setSourceUri(e.target.value)}
            placeholder="Index, file path, or rtsp://..."
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white md:col-span-2"
            required
          />
          <div className="flex gap-2">
            <input
              value={floorLabel}
              onChange={(e) => setFloorLabel(e.target.value)}
              placeholder="Floor"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            />
            <button
              type="submit"
              disabled={busy}
              className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3 py-2 text-xs font-medium text-white shrink-0"
            >
              <Plus className="w-3.5 h-3.5" /> Add
            </button>
          </div>
        </form>
        {msg && <p className="mt-2 text-xs text-emerald-300">{msg}</p>}
        {browserCamId && (
          <div className="mt-2 flex items-center gap-3 text-xs text-emerald-300">
            <span>Browser webcam streaming active.</span>
            <button
              type="button"
              onClick={stopBrowserCamera}
              className="rounded bg-rose-600/80 hover:bg-rose-500 px-2 py-0.5 text-[11px] text-white"
            >
              Stop Browser Camera
            </button>
          </div>
        )}
      </div>

      {isOvercrowded && (
        <div
          role="alert"
          className="rounded-xl border-2 border-rose-500 bg-rose-950/90 px-5 py-3.5 flex items-center justify-between text-rose-100 animate-pulse"
        >
          <div className="flex items-center gap-3">
            <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0" />
            <div>
              <div className="text-sm font-bold uppercase tracking-wide">OVERCROWDING ALERT</div>
              <div className="text-xs">Live occupancy ({totalOccupancy} people) exceeded your threshold ({maxThreshold}).</div>
            </div>
          </div>
          <span className="text-xs font-semibold bg-rose-600 px-2.5 py-1 rounded-full">CRITICAL</span>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <button
            onClick={() => {
              setFullscreenId(null);
              setGrid(1);
            }}
            className={`px-2.5 py-1 rounded-lg text-xs border ${grid === 1 && !fullscreenId ? "border-emerald-500 text-emerald-300 bg-emerald-500/10" : "border-slate-700 text-slate-300"}`}
          >
            1x1
          </button>
          <button
            onClick={() => {
              setFullscreenId(null);
              setGrid(2);
            }}
            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs border ${grid === 2 && !fullscreenId ? "border-emerald-500 text-emerald-300 bg-emerald-500/10" : "border-slate-700 text-slate-300"}`}
          >
            <Grid2x2 className="w-3.5 h-3.5" /> 2x2
          </button>
          <button
            onClick={() => {
              setFullscreenId(null);
              setGrid(3);
            }}
            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs border ${grid === 3 && !fullscreenId ? "border-emerald-500 text-emerald-300 bg-emerald-500/10" : "border-slate-700 text-slate-300"}`}
          >
            <Grid3x3 className="w-3.5 h-3.5" /> 3x3
          </button>
        </div>

        <div className="flex items-center gap-3 text-xs">
          <div className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1">
            <span className="text-slate-300">Max Occupancy:</span>
            <input
              type="number"
              min={1}
              value={thresholdInput}
              onChange={(e) => setThresholdInput(Math.max(1, Number(e.target.value)))}
              aria-label="Max Occupancy Threshold"
              className="w-14 rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5 text-xs text-white"
            />
            <button
              type="button"
              onClick={() => setMaxThreshold(thresholdInput)}
              className="rounded bg-rose-600 hover:bg-rose-500 px-2 py-0.5 text-xs font-medium text-white"
            >
              Set
            </button>
          </div>
          <button
            onClick={() => setShowBoxes((v) => !v)}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border ${showBoxes ? "border-emerald-500 text-emerald-300 bg-emerald-500/10" : "border-slate-700 text-slate-400"}`}
          >
            {showBoxes ? <Eye className="w-3.5 h-3.5" /> : <EyeOff className="w-3.5 h-3.5" />}
            Boxes & IDs
          </button>
          <button
            onClick={() => setBlurFaces((v) => !v)}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border ${blurFaces ? "border-amber-500 text-amber-300 bg-amber-500/10" : "border-slate-700 text-slate-400"}`}
          >
            Face Blur {blurFaces ? "ON" : "OFF"}
          </button>
        </div>
      </div>

      <div className={`grid ${gridCols} gap-4`}>
        {visibleCameras.map((cam, idx) => {
          const effectiveStatus = streamFailed[cam.id] ? "offline" : cam.status;
          return (
          <div key={cam.id} className="rounded-xl border border-slate-800 bg-slate-900/70 overflow-hidden flex flex-col">
            <div className="px-4 py-2.5 border-b border-slate-800 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <span
                  className={`w-2 h-2 rounded-full shrink-0 ${effectiveStatus === "online" ? "bg-emerald-400" : effectiveStatus === "degraded" ? "bg-amber-400" : "bg-rose-500"}`}
                />
                <span className="text-xs font-semibold text-white whitespace-nowrap" title={cam.name}>
                  Cam {idx + 1}
                </span>
                <span
                  className={`text-[10px] font-semibold uppercase px-1.5 py-0.5 rounded shrink-0 ${
                    effectiveStatus === "online"
                      ? "bg-emerald-500/15 text-emerald-300"
                      : effectiveStatus === "degraded"
                      ? "bg-amber-500/15 text-amber-300"
                      : "bg-rose-500/15 text-rose-300"
                  }`}
                >
                  {effectiveStatus}
                </span>
              </div>
              <div className="flex items-center gap-1.5 text-[11px] text-slate-400 shrink-0">
                <button
                  onClick={() => setFullscreenId(fullscreenId === cam.id ? null : cam.id)}
                  title="Toggle Fullscreen"
                  className="p-1 rounded hover:bg-slate-800 text-slate-300"
                >
                  <Maximize2 className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={() => handleDelete(cam.id)}
                  title="Delete Camera"
                  className="p-1 rounded hover:bg-slate-800 text-rose-400"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
            <div className="relative aspect-video bg-slate-950 flex items-center justify-center">
              {effectiveStatus === "online" || effectiveStatus === "degraded" ? (
                <>
                  <img
                    src={`/api/v1/cameras/${cam.id}/stream?boxes=${showBoxes ? 1 : 0}&blur_faces=${blurFaces ? 1 : 0}&token=${encodeURIComponent(token)}`}
                    alt={cam.name}
                    onError={() => setStreamFailed((prev) => ({ ...prev, [cam.id]: true }))}
                    className="w-full h-full object-contain"
                  />
                  <div className="absolute top-2 left-2 rounded-full bg-slate-950/80 border border-emerald-500/40 px-2.5 py-1 text-xs font-semibold text-emerald-300">
                    Live Count: {cam.tracks_count}
                  </div>
                </>
              ) : (
                <div className="text-center p-4 space-y-2">
                  <div className="text-xs font-semibold uppercase tracking-wider text-rose-400">OFFLINE</div>
                  {(cam.last_error || streamFailed[cam.id]) && (
                    <div className="text-xs text-amber-300">
                      {cam.last_error || "Camera disconnected"}
                    </div>
                  )}
                  {streamFailed[cam.id] && (
                    <button
                      type="button"
                      onClick={() => setStreamFailed((prev) => ({ ...prev, [cam.id]: false }))}
                      className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-[11px] text-slate-200"
                    >
                      Retry stream
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
          );
        })}
        {visibleCameras.length === 0 && (
          <div className="col-span-full rounded-xl border border-dashed border-slate-800 p-10 text-center text-xs text-slate-400">
            No cameras registered yet. Add the built-in <code>samples/demo.mp4</code> or a USB webcam above.
          </div>
        )}
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-white">Overcrowding Alerts Log ({alerts.length})</h3>
          {alerts.length > 0 && (
            <button
              onClick={async () => {
                const res = await fetch("/api/v1/alerts?alert_type=overcrowding", {
                  method: "DELETE",
                  headers: authHeaders,
                });
                if (res.ok) setAlerts([]);
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1 text-xs font-medium text-rose-300 hover:bg-rose-500/20 transition"
            >
              <Trash2 className="w-3.5 h-3.5" />
              Clear Log
            </button>
          )}
        </div>
        {alerts.length === 0 ? (
          <p className="text-xs text-slate-400">No overcrowding alerts triggered yet. Lower Max Occupancy above (e.g. 2) to test.</p>
        ) : (
          <div className="space-y-2">
            {alerts.map((a) => (
              <div key={a.id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 flex items-center justify-between gap-3">
                <div className="space-y-1">
                  <div className="text-xs font-semibold text-rose-300">{a.explanation}</div>
                  <div className="text-[11px] text-slate-400">Logged at {a.created_at}</div>
                </div>
                <span className="text-[10px] font-mono-data text-slate-400 border border-slate-800 rounded px-2 py-0.5 shrink-0">
                  Metadata only · Zero-media privacy
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
