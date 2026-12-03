import { useEffect, useRef, useState } from "react";
import { Camera, Grid2x2, Grid3x3, Maximize2, Plus, Play, Trash2, Upload, Eye, EyeOff, AlertTriangle, Image as ImageIcon } from "lucide-react";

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
}

export function CameraWall({ token }: Props) {
  const [cameras, setCameras] = useState<CameraItem[]>([]);
  const [grid, setGrid] = useState<1 | 2 | 3>(2);
  const [fullscreenId, setFullscreenId] = useState<string | null>(null);
  const [showBoxes, setShowBoxes] = useState(true);
  const [blurFaces, setBlurFaces] = useState(false);

  const [name, setName] = useState("Demo Entrance");
  const [sourceType, setSourceType] = useState<"file" | "webcam" | "webcam_secondary" | "http" | "rtsp">("file");
  const [sourceUri, setSourceUri] = useState("samples/demo.mp4");
  const [floorLabel, setFloorLabel] = useState("Ground Floor");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [maxThreshold, setMaxThreshold] = useState<number>(10);
  const [thresholdInput, setThresholdInput] = useState<number>(10);
  const [alerts, setAlerts] = useState<OvercrowdAlert[]>([]);
  const [streamFailed, setStreamFailed] = useState<Record<string, boolean>>({});
  const wasOverRef = useRef(false);

  const authHeaders = { Authorization: `Bearer ${token}` };

  async function refresh() {
    try {
      const [cRes, aRes] = await Promise.all([
        fetch("/api/v1/cameras", { headers: authHeaders }),
        fetch("/api/v1/alerts", { headers: authHeaders }),
      ]);
      if (cRes.ok) {
        const data = await cRes.json();
        const items: CameraItem[] = data.items || [];
        setCameras(items);
        setStreamFailed((prev) => {
          const next = { ...prev };
          for (const c of items) {
            if (c.status === "offline") next[c.id] = false;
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
    const timer = setInterval(refresh, 3000);
    return () => clearInterval(timer);
  }, [token]);

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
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
        setMsg(`Added ${data.name}. Click Test & Stream to start inference.`);
        await refresh();
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 3 * 1024 * 1024 * 1024) {
      setMsg("File exceeds 3 GB maximum limit.");
      return;
    }
    setBusy(true);
    setMsg(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await fetch("/api/v1/cameras/upload", {
        method: "POST",
        headers: authHeaders,
        body: form,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setMsg(data.detail || "Upload failed");
      } else {
        setSourceType("file");
        setSourceUri(data.path);
        const kind = data.media_type === "photo" ? "photo" : "video";
        setMsg(`Uploaded ${kind}: ${data.filename}. Click + Add to register.`);
      }
    } catch {
      setMsg("Network error during upload.");
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  }

  async function handleTest(id: string) {
    setMsg(null);
    setStreamFailed((prev) => ({ ...prev, [id]: false }));
    try {
      const res = await fetch(`/api/v1/cameras/${id}/test`, {
        method: "POST",
        headers: authHeaders,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setMsg(data.detail || "Connection test failed");
      } else {
        setMsg(`Stream started (${data.probe?.width}x${data.probe?.height}, ${data.probe?.latency_ms}ms)`);
        await refresh();
      }
    } catch {
      setMsg("Network error while starting camera stream");
    }
  }

  async function handleDelete(id: string) {
    try {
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
          <div className="flex flex-wrap items-center gap-2">
            <label className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800 cursor-pointer">
              <Upload className="w-3.5 h-3.5" />
              Upload Video (≤3 GB, 4h)
              <input type="file" accept=".mp4,.avi,.mov,.mkv,.webm" onChange={handleUpload} className="hidden" />
            </label>
            <label className="inline-flex items-center gap-2 rounded-lg border border-emerald-500/40 bg-emerald-600/15 px-3 py-1.5 text-xs text-emerald-300 hover:bg-emerald-600/25 cursor-pointer">
              <ImageIcon className="w-3.5 h-3.5" />
              Upload Photo
              <input type="file" accept=".jpg,.jpeg,.png,.webp,.bmp" onChange={handleUpload} className="hidden" />
            </label>
          </div>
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
              const v = e.target.value as "file" | "webcam" | "webcam_secondary" | "http" | "rtsp";
              setSourceType(v);
              if (!floorLabel.trim()) setFloorLabel("Ground Floor");
              if (v === "file") {
                setName("Demo Entrance");
                setSourceUri("samples/demo.mp4");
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
            <option value="file">Uploaded Video / Photo</option>
            <option value="webcam">Webcam</option>
            <option value="webcam_secondary">USB Webcam (Secondary Camera)</option>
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
        {visibleCameras.map((cam) => {
          const effectiveStatus = streamFailed[cam.id] ? "offline" : cam.status;
          return (
          <div key={cam.id} className="rounded-xl border border-slate-800 bg-slate-900/70 overflow-hidden flex flex-col">
            <div className="px-4 py-2.5 border-b border-slate-800 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <span
                  className={`w-2 h-2 rounded-full shrink-0 ${effectiveStatus === "online" ? "bg-emerald-400" : effectiveStatus === "degraded" ? "bg-amber-400" : "bg-rose-500"}`}
                />
                <span className="text-xs font-semibold text-white truncate">{cam.name}</span>
                <span
                  className={`text-[10px] font-semibold uppercase px-1.5 py-0.5 rounded ${
                    effectiveStatus === "online"
                      ? "bg-emerald-500/15 text-emerald-300"
                      : effectiveStatus === "degraded"
                      ? "bg-amber-500/15 text-amber-300"
                      : "bg-rose-500/15 text-rose-300"
                  }`}
                >
                  {effectiveStatus}
                </span>
                <span className="text-[11px] text-slate-400 uppercase">{cam.source_type}</span>
                {cam.mount_type === "situational_view" && (
                  <span className="text-[10px] rounded bg-amber-500/20 text-amber-300 px-1.5 py-0.5">Situational</span>
                )}
              </div>
              <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
                <span>{cam.tracks_count} ppl</span>
                <span>· {cam.fps.toFixed(1)} fps</span>
                <button
                  onClick={() => handleTest(cam.id)}
                  title="Test & Start Stream"
                  className="p-1 rounded hover:bg-slate-800 text-emerald-400"
                >
                  <Play className="w-3.5 h-3.5" />
                </button>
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
                  <button
                    onClick={() => handleTest(cam.id)}
                    className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
                  >
                    <Play className="w-3.5 h-3.5 text-emerald-400" />
                    Test & Start Stream
                  </button>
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
                {a.snapshot_key && (
                  <img
                    src={`/api/v1/media/${a.snapshot_key}?token=${encodeURIComponent(token)}`}
                    alt="Overcrowding snapshot"
                    className="w-28 h-16 object-cover rounded border border-slate-700 shrink-0"
                  />
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
