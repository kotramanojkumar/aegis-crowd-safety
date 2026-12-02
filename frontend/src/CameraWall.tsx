import { useEffect, useRef, useState } from "react";
import { Camera, Grid2x2, Grid3x3, Maximize2, Plus, Play, Trash2, Upload, Eye, EyeOff, Smartphone, X, Ban, AlertTriangle, Usb, RefreshCw } from "lucide-react";

export interface CameraItem {
  id: string;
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

interface UsbDevice {
  index: number;
  name: string;
  backend: string;
  width: number;
  height: number;
  status: string;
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
  const [sourceType, setSourceType] = useState<"webcam" | "rtsp" | "http" | "file">("file");
  const [sourceUri, setSourceUri] = useState("samples/demo.mp4");
  const [floorLabel, setFloorLabel] = useState("Ground Floor");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [pairModal, setPairModal] = useState<{ qr_svg: string; connect_url: string; public_base_url?: string; ttl: number } | null>(null);
  const [publicBaseUrl, setPublicBaseUrl] = useState("");
  const [usbModal, setUsbModal] = useState(false);
  const [usbDevices, setUsbDevices] = useState<UsbDevice[]>([]);
  const [usbScanning, setUsbScanning] = useState(false);
  const [selectedUsbIdx, setSelectedUsbIdx] = useState<string>("0");
  const [maxThreshold, setMaxThreshold] = useState<number>(10);
  const [thresholdInput, setThresholdInput] = useState<number>(10);
  const [alerts, setAlerts] = useState<OvercrowdAlert[]>([]);
  const wasOverRef = useRef(false);

  const authHeaders = { Authorization: `Bearer ${token}` };

  async function refresh() {
    const [cRes, aRes] = await Promise.all([
      fetch("/api/v1/cameras", { headers: authHeaders }),
      fetch("/api/v1/alerts", { headers: authHeaders }),
    ]);
    if (cRes.ok) {
      const data = await cRes.json();
      setCameras(data.items || []);
    }
    if (aRes.ok) {
      const aData = await aRes.json();
      setAlerts((aData.items || []).slice(0, 10));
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
          source_type: sourceType,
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
      const data = await res.json();
      if (!res.ok) {
        setMsg(data.detail || "Upload failed");
      } else {
        setSourceType("file");
        setSourceUri(data.path);
        setMsg(`Uploaded ${data.filename}`);
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleTest(id: string) {
    setMsg(null);
    const res = await fetch(`/api/v1/cameras/${id}/test`, {
      method: "POST",
      headers: authHeaders,
    });
    const data = await res.json();
    if (!res.ok) {
      setMsg(data.detail || "Connection test failed");
    } else {
      setMsg(`Stream started (${data.probe?.width}x${data.probe?.height}, ${data.probe?.latency_ms}ms)`);
      await refresh();
    }
  }

  async function handleDelete(id: string) {
    await fetch(`/api/v1/cameras/${id}`, { method: "DELETE", headers: authHeaders });
    if (fullscreenId === id) setFullscreenId(null);
    await refresh();
  }

  async function openPhonePairing(overrideUrl?: string) {
    const res = await fetch("/api/v1/mobile/pair", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ public_base_url: (overrideUrl ?? publicBaseUrl) || null }),
    });
    if (res.ok) {
      const data = await res.json();
      setPublicBaseUrl(data.public_base_url || "");
      setPairModal({ qr_svg: data.qr_svg, connect_url: data.connect_url, public_base_url: data.public_base_url, ttl: data.ttl_seconds || 120 });
    }
  }

  async function scanUsbDevices() {
    setUsbScanning(true);
    try {
      const res = await fetch("/api/v1/cameras/devices", { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        const items: UsbDevice[] = data.items || [];
        setUsbDevices(items);
        if (items.length > 0) setSelectedUsbIdx(String(items[0].index));
      }
    } finally {
      setUsbScanning(false);
    }
  }

  async function addSelectedUsbCamera() {
    const dev = usbDevices.find((d) => String(d.index) === selectedUsbIdx);
    const camName = dev ? `${dev.name} (${dev.width}x${dev.height})` : `USB Camera ${selectedUsbIdx}`;
    const res = await fetch("/api/v1/cameras", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ name: camName, source_type: "webcam", source_uri: selectedUsbIdx, floor_label: "Ground Floor" }),
    });
    if (res.ok) {
      const created = await res.json();
      setUsbModal(false);
      await handleTest(created.id);
    }
  }

  async function revokePhone(id: string) {
    await fetch(`/api/v1/mobile/${id}/revoke`, { method: "POST", headers: authHeaders });
    await refresh();
  }

  useEffect(() => {
    if (!pairModal) return;
    const t = setInterval(() => {
      setPairModal((prev) => {
        if (!prev) return null;
        if (prev.ttl <= 1) {
          openPhonePairing();
          return prev;
        }
        return { ...prev, ttl: prev.ttl - 1 };
      });
    }, 1000);
    return () => clearInterval(t);
  }, [pairModal !== null]);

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
            <button
              type="button"
              onClick={() => {
                setUsbModal(true);
                scanUsbDevices();
              }}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600/20 border border-emerald-500/40 hover:bg-emerald-600/30 px-3 py-1.5 text-xs font-medium text-emerald-300"
            >
              <Usb className="w-3.5 h-3.5" /> Add USB Camera
            </button>
            <button
              type="button"
              onClick={() => openPhonePairing()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 px-3 py-1.5 text-xs font-medium text-white"
            >
              <Smartphone className="w-3.5 h-3.5" /> Connect Phone (QR)
            </button>
            <label className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800 cursor-pointer">
              <Upload className="w-3.5 h-3.5" />
              Upload Video File
              <input type="file" accept=".mp4,.avi,.mov,.mkv,.webm" onChange={handleUpload} className="hidden" />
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
              const v = e.target.value as "webcam" | "rtsp" | "http" | "file";
              setSourceType(v);
              if (v === "webcam") setSourceUri("0");
              if (v === "file") setSourceUri("samples/demo.mp4");
              if (v === "rtsp") setSourceUri("rtsp://");
              if (v === "http") setSourceUri("http://192.168.1.10:8080/video");
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="file">Uploaded / Video File</option>
            <option value="webcam">USB Webcam (index)</option>
            <option value="http">HTTP / IP Webcam URL</option>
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
        {visibleCameras.map((cam) => (
          <div key={cam.id} className="rounded-xl border border-slate-800 bg-slate-900/70 overflow-hidden flex flex-col">
            <div className="px-4 py-2.5 border-b border-slate-800 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <span
                  className={`w-2 h-2 rounded-full shrink-0 ${cam.status === "online" ? "bg-emerald-400" : cam.status === "degraded" ? "bg-amber-400" : "bg-slate-500"}`}
                />
                <span className="text-xs font-semibold text-white truncate">{cam.name}</span>
                <span className="text-[11px] text-slate-400 uppercase">{cam.source_type}</span>
                {cam.mount_type === "situational_view" && (
                  <span className="text-[10px] rounded bg-amber-500/20 text-amber-300 px-1.5 py-0.5">Situational</span>
                )}
              </div>
              <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
                <span>{cam.tracks_count} ppl</span>
                <span>· {cam.fps.toFixed(1)} fps</span>
                {cam.source_type === "mobile" ? (
                  <button onClick={() => revokePhone(cam.id)} title="Revoke Phone" className="p-1 rounded hover:bg-slate-800 text-amber-400">
                    <Ban className="w-3.5 h-3.5" />
                  </button>
                ) : (
                  <button
                    onClick={() => handleTest(cam.id)}
                    title="Test & Start Stream"
                    className="p-1 rounded hover:bg-slate-800 text-emerald-400"
                  >
                    <Play className="w-3.5 h-3.5" />
                  </button>
                )}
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
              {cam.status === "online" || cam.status === "degraded" ? (
                <>
                  <img
                    src={`/api/v1/cameras/${cam.id}/stream?boxes=${showBoxes ? 1 : 0}&blur_faces=${blurFaces ? 1 : 0}&token=${encodeURIComponent(token)}`}
                    alt={cam.name}
                    className="w-full h-full object-contain"
                  />
                  <div className="absolute top-2 left-2 rounded-full bg-slate-950/80 border border-emerald-500/40 px-2.5 py-1 text-xs font-semibold text-emerald-300">
                    Live Count: {cam.tracks_count}
                  </div>
                </>
              ) : (
                <div className="text-center p-4 space-y-2">
                  {cam.last_error && <div className="text-xs text-amber-300">{cam.last_error}</div>}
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
        ))}
        {visibleCameras.length === 0 && (
          <div className="col-span-full rounded-xl border border-dashed border-slate-800 p-10 text-center text-xs text-slate-400">
            No cameras registered yet. Add the built-in <code>samples/demo.mp4</code> or a USB webcam above.
          </div>
        )}
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <h3 className="text-sm font-semibold text-white">Overcrowding Alerts Log ({alerts.length})</h3>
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

      {usbModal && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <Usb className="w-4 h-4 text-emerald-400" /> Add USB Camera
              </h3>
              <button onClick={() => setUsbModal(false)} className="text-slate-400 hover:text-white"><X className="w-4 h-4" /></button>
            </div>
            <div className="flex items-center justify-between gap-2">
              <select
                value={selectedUsbIdx}
                onChange={(e) => setSelectedUsbIdx(e.target.value)}
                className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
              >
                {usbDevices.length === 0 ? (
                  <option value="0">No USB cameras detected (index 0)</option>
                ) : (
                  usbDevices.map((d) => (
                    <option key={d.index} value={String(d.index)}>
                      {d.name} · {d.width}x{d.height} ({d.backend})
                    </option>
                  ))
                )}
              </select>
              <button
                type="button"
                onClick={scanUsbDevices}
                disabled={usbScanning}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-200 hover:bg-slate-800"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${usbScanning ? "animate-spin" : ""}`} /> Rescan devices
              </button>
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setUsbModal(false)} className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300">Cancel</button>
              <button type="button" onClick={addSelectedUsbCamera} className="rounded-lg bg-emerald-600 hover:bg-emerald-500 px-4 py-1.5 text-xs font-medium text-white">Save & Stream</button>
            </div>
          </div>
        </div>
      )}

      {pairModal && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <div className="w-full max-w-sm rounded-2xl border border-slate-700 bg-slate-900 p-6 space-y-4 text-center">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">Scan QR on Phone (HTTPS)</h3>
              <button onClick={() => setPairModal(null)} className="text-slate-400 hover:text-white"><X className="w-4 h-4" /></button>
            </div>
            <div className="text-left space-y-1">
              <label className="text-[11px] text-slate-400">Public HTTPS URL (LAN IP or Cloudflare Tunnel):</label>
              <div className="flex gap-1">
                <input
                  value={publicBaseUrl}
                  onChange={(e) => setPublicBaseUrl(e.target.value)}
                  placeholder="https://xxxx.trycloudflare.com"
                  className="flex-1 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
                />
                <button type="button" onClick={() => openPhonePairing(publicBaseUrl)} className="rounded bg-sky-600 px-2 py-1 text-xs text-white">Update QR</button>
              </div>
            </div>
            <div className="bg-white p-4 rounded-xl inline-block" dangerouslySetInnerHTML={{ __html: pairModal.qr_svg }} />
            <div className="text-xs text-slate-300">Single-use token · auto-refreshes in <strong>{pairModal.ttl}s</strong></div>
            <input readOnly value={pairModal.connect_url} className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] text-slate-300" />
          </div>
        </div>
      )}
    </div>
  );
}
