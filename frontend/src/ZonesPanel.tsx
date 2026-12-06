import { useEffect, useState } from "react";
import { Layers, Plus, Trash2, ArrowUpDown, Pencil, Undo2 } from "lucide-react";
import type { CameraItem } from "./CameraWall";

interface ZoneItem {
  id: string;
  camera_id: string;
  name: string;
  zone_type: string;
  polygon_norm?: number[][];
  area_sqm: number;
  max_occupancy: number;
  density_limit: number;
  is_calibrated: boolean;
}

interface TripwireItem {
  id: string;
  camera_id: string;
  name: string;
  line_norm: number[][];
}

export interface LiveTelemetry {
  venue: {
    total_occupancy: number;
    total_entries: number;
    total_exits: number;
    cameras_online: number;
    cameras_total: number;
    active_alerts?: number;
  };
  zones: Array<{
    zone_id: string;
    name: string;
    occupancy: number;
    density_sqm: number | null;
    avg_speed: number;
    max_dwell_sec: number;
    risk_level: string;
    dominant_flow_deg?: number;
    counterflow_detected?: boolean;
    persistent_congestion?: boolean;
    bottleneck_detected?: boolean;
    stationary_accumulation?: boolean;
    flow_confidence?: number;
    zone_entries?: number;
    zone_exits?: number;
  }>;
  tripwires: Array<{
    tripwire_id: string;
    name: string;
    entries: number;
    exits: number;
  }>;
}

interface Props {
  token: string;
  activeVenueId?: string;
  live: LiveTelemetry | null;
}

function formatApiError(detail: unknown, fallback: string): string {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const msgs = detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object" && "msg" in item) {
          const loc = Array.isArray((item as { loc?: unknown[] }).loc)
            ? (item as { loc: unknown[] }).loc.slice(1).join(".")
            : "";
          const m = String((item as { msg: unknown }).msg);
          return loc ? `${loc}: ${m}` : m;
        }
        return "";
      })
      .filter(Boolean);
    if (msgs.length > 0) return msgs.join("; ");
  }
  return fallback;
}

export function ZonesPanel({ token, activeVenueId = "", live }: Props) {
  const [cameras, setCameras] = useState<CameraItem[]>([]);
  const [zones, setZones] = useState<ZoneItem[]>([]);
  const [tripwires, setTripwires] = useState<TripwireItem[]>([]);

  const [camId, setCamId] = useState("");
  const [videoRatio, setVideoRatio] = useState("16 / 9");
  const [drawMode, setDrawMode] = useState<"zone" | "tripwire">("zone");
  const [points, setPoints] = useState<Array<[number, number]>>([]);

  const [zoneName, setZoneName] = useState("Concourse Center");
  const [zoneType, setZoneType] = useState("normal");
  const [areaSqm, setAreaSqm] = useState(25);
  const [maxOcc, setMaxOcc] = useState(20);
  const [densityLimit, setDensityLimit] = useState(3.5);
  const [editingZoneId, setEditingZoneId] = useState<string | null>(null);
  const [twName, setTwName] = useState("Main Gate Line");
  const [msg, setMsg] = useState<string | null>(null);

  const authHeaders = { Authorization: `Bearer ${token}` };

  async function refresh() {
    const vq = activeVenueId ? `?venue_id=${encodeURIComponent(activeVenueId)}` : "";
    try {
      const [cRes, zRes, tRes] = await Promise.all([
        fetch(`/api/v1/cameras${vq}`, { headers: authHeaders }),
        fetch(`/api/v1/zones${vq}`, { headers: authHeaders }),
        fetch(`/api/v1/tripwires${vq}`, { headers: authHeaders }),
      ]);
      if (cRes.ok) {
        const cData = await cRes.json();
        setCameras(cData.items || []);
        if (!camId && cData.items?.length) setCamId(cData.items[0].id);
      }
      if (zRes.ok) setZones((await zRes.json()).items || []);
      if (tRes.ok) setTripwires((await tRes.json()).items || []);
    } catch {
      setMsg("Unable to refresh zones and tripwires.");
    }
  }

  useEffect(() => {
    refresh();
  }, [token]);

  function handleCanvasClick(e: React.MouseEvent<SVGSVGElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = Number(((e.clientX - rect.left) / rect.width).toFixed(3));
    const y = Number(((e.clientY - rect.top) / rect.height).toFixed(3));
    if (drawMode === "tripwire") {
      setPoints((prev) => (prev.length >= 2 ? [[x, y]] : [...prev, [x, y]]));
    } else {
      setPoints((prev) => [...prev, [x, y]]);
    }
  }

  function startEditZone(z: ZoneItem) {
    setEditingZoneId(z.id);
    setCamId(z.camera_id);
    setZoneName(z.name);
    setZoneType(z.zone_type);
    setAreaSqm(z.area_sqm > 0 ? z.area_sqm : 25);
    setMaxOcc(z.max_occupancy > 0 ? z.max_occupancy : 20);
    setDensityLimit(z.density_limit > 0 ? z.density_limit : 3.5);
    setDrawMode("zone");
    const polyPts: Array<[number, number]> =
      z.polygon_norm && z.polygon_norm.length >= 3
        ? z.polygon_norm.filter((pt) => pt.length >= 2).map((pt): [number, number] => [pt[0], pt[1]])
        : [];
    setPoints(polyPts);
    setMsg(`Editing zone "${z.name}". Update fields and click Update Zone.`);
  }

  function cancelEditZone() {
    setEditingZoneId(null);
    setPoints([]);
    setMsg(null);
  }

  async function saveZone(e: React.FormEvent) {
    e.preventDefault();
    if (!camId) return setMsg("Register a camera first.");
    const validArea = Number(areaSqm);
    const calibrated = Number.isFinite(validArea) && validArea > 0.1;
    const safeArea = calibrated ? Math.min(100000, validArea) : 20.0;
    const safeMaxOcc = Math.max(1, Math.min(50000, Math.round(Number(maxOcc) || 1)));
    const safeDensity = Math.max(0.1, Math.min(20.0, Number(densityLimit) || 0.1));
    try {
      if (editingZoneId) {
        const patchBody: Record<string, unknown> = {
          name: zoneName.trim(),
          zone_type: zoneType,
          area_sqm: safeArea,
          max_occupancy: safeMaxOcc,
          density_limit: safeDensity,
          is_calibrated: calibrated,
        };
        if (points.length >= 3) {
          patchBody.polygon_norm = points;
        }
        const res = await fetch(`/api/v1/zones/${editingZoneId}`, {
          method: "PATCH",
          headers: { ...authHeaders, "Content-Type": "application/json" },
          body: JSON.stringify(patchBody),
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok) {
          setEditingZoneId(null);
          setPoints([]);
          setMsg("Zone updated & synced to vision worker.");
          await refresh();
        } else {
          setMsg(formatApiError(data.detail, "Failed to update zone."));
        }
        return;
      }

      const poly = points.length >= 3 ? points : [[0.1, 0.15], [0.9, 0.15], [0.9, 0.9], [0.1, 0.9]];
      const res = await fetch("/api/v1/zones", {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({
          camera_id: camId,
          name: zoneName.trim(),
          zone_type: zoneType,
          polygon_norm: poly,
          area_sqm: safeArea,
          max_occupancy: safeMaxOcc,
          density_limit: safeDensity,
          is_calibrated: calibrated,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setPoints([]);
        setMsg("Zone created & synced to vision worker.");
        await refresh();
      } else {
        setMsg(formatApiError(data.detail, "Failed to create zone."));
      }
    } catch {
      setMsg("Network error while saving zone.");
    }
  }

  async function addTripwire(e: React.FormEvent) {
    e.preventDefault();
    if (!camId) return setMsg("Register a camera first.");
    const line = points.length === 2 ? points : [[0.15, 0.5], [0.85, 0.5]];
    try {
      const res = await fetch("/api/v1/tripwires", {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({
          camera_id: camId,
          name: twName,
          line_norm: line,
          direction_vec: [0, -1],
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setPoints([]);
        setMsg("Tripwire created & synced to vision worker.");
        await refresh();
      } else {
        setMsg(data.detail || "Failed to create tripwire.");
      }
    } catch {
      setMsg("Network error while creating tripwire.");
    }
  }

  async function delZone(id: string) {
    try {
      await fetch(`/api/v1/zones/${id}`, { method: "DELETE", headers: authHeaders });
      await refresh();
    } catch {
      setMsg("Failed to delete zone.");
    }
  }

  async function delTripwire(id: string) {
    try {
      await fetch(`/api/v1/tripwires/${id}`, { method: "DELETE", headers: authHeaders });
      await refresh();
    } catch {
      setMsg("Failed to delete tripwire.");
    }
  }

  const selectedCam = cameras.find((c) => c.id === camId);
  const cameraZones = camId ? zones.filter((z) => z.camera_id === camId) : zones;
  const cameraTripwires = camId ? tripwires.filter((t) => t.camera_id === camId) : tripwires;

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <Pencil className="w-4 h-4 text-emerald-400" />
            Interactive Zone & Tripwire Drawer
          </h3>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select aria-label="Select camera for zone drawing" value={camId} onChange={(e) => { setCamId(e.target.value); setVideoRatio("16 / 9"); }} className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-white">
              {cameras.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
            <button
              type="button"
              onClick={() => { setDrawMode("zone"); setPoints([]); }}
              className={`px-2.5 py-1.5 rounded-lg border ${drawMode === "zone" ? "border-sky-500 bg-sky-500/10 text-sky-300" : "border-slate-700 text-slate-300"}`}
            >
              Draw Zone Polygon
            </button>
            <button
              type="button"
              onClick={() => { setDrawMode("tripwire"); setPoints([]); }}
              className={`px-2.5 py-1.5 rounded-lg border ${drawMode === "tripwire" ? "border-amber-500 bg-amber-500/10 text-amber-300" : "border-slate-700 text-slate-300"}`}
            >
              Draw Tripwire Line
            </button>
            <button
              type="button"
              onClick={() => setPoints((p) => p.slice(0, -1))}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-700 text-slate-300 hover:bg-slate-800"
            >
              <Undo2 className="w-3.5 h-3.5" /> Undo ({points.length})
            </button>
          </div>
        </div>

        <div
          className="relative mx-auto max-h-80 w-full rounded-lg overflow-hidden border border-slate-800 bg-slate-950"
          style={{ aspectRatio: videoRatio }}
        >
          {selectedCam && (selectedCam.status === "online" || selectedCam.status === "degraded") ? (
            <img
              src={`/api/v1/cameras/${selectedCam.id}/stream?boxes=1&token=${encodeURIComponent(token)}`}
              alt={selectedCam.name}
              onLoad={(e) => {
                const img = e.currentTarget;
                if (img.naturalWidth > 0 && img.naturalHeight > 0) {
                  setVideoRatio(`${img.naturalWidth} / ${img.naturalHeight}`);
                }
              }}
              className="w-full h-full object-fill pointer-events-none select-none"
            />
          ) : (
            <div className="w-full h-full flex items-center justify-center text-xs text-slate-500">
              Click inside this canvas to place {drawMode === "zone" ? "polygon vertices (3+)" : "2 tripwire endpoints"} (or start camera stream on Camera Wall)
            </div>
          )}
          <svg
            viewBox="0 0 1 1"
            preserveAspectRatio="none"
            aria-label="Zone and tripwire drawing canvas"
            onClick={handleCanvasClick}
            className="absolute inset-0 w-full h-full cursor-crosshair"
          >
            {cameraZones.map((z) =>
              z.polygon_norm && z.polygon_norm.length >= 3 ? (
                <polygon
                  key={`saved-z-${z.id}`}
                  points={z.polygon_norm.map(([x, y]) => `${x},${y}`).join(" ")}
                  fill="rgba(16, 185, 129, 0.14)"
                  stroke="#10b981"
                  strokeWidth="0.004"
                />
              ) : null
            )}
            {cameraTripwires.map((tw) =>
              tw.line_norm && tw.line_norm.length === 2 ? (
                <line
                  key={`saved-tw-${tw.id}`}
                  x1={tw.line_norm[0][0]}
                  y1={tw.line_norm[0][1]}
                  x2={tw.line_norm[1][0]}
                  y2={tw.line_norm[1][1]}
                  stroke="#f59e0b"
                  strokeWidth="0.005"
                  strokeDasharray="0.015 0.01"
                />
              ) : null
            )}
            {drawMode === "zone" && points.length >= 2 && (
              <polygon
                points={points.map(([x, y]) => `${x},${y}`).join(" ")}
                fill="rgba(56, 189, 248, 0.2)"
                stroke="#38bdf8"
                strokeWidth="0.006"
              />
            )}
            {drawMode === "tripwire" && points.length === 2 && (
              <line
                x1={points[0][0]}
                y1={points[0][1]}
                x2={points[1][0]}
                y2={points[1][1]}
                stroke="#facc15"
                strokeWidth="0.008"
              />
            )}
            {points.map(([x, y], i) => (
              <circle key={i} cx={x} cy={y} r="0.012" fill={drawMode === "zone" ? "#38bdf8" : "#facc15"} />
            ))}
          </svg>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <form onSubmit={saveZone} className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <Layers className="w-4 h-4 text-sky-400" /> {editingZoneId ? "Edit Calibrated Zone" : "Save Calibrated Zone"}
          </h3>
          <div className="grid grid-cols-2 gap-2">
            <input value={zoneName} onChange={(e) => setZoneName(e.target.value)} placeholder="Zone Name" className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white" required />
            <select
              value={zoneType}
              onChange={(e) => {
                const t = e.target.value;
                setZoneType(t);
                if (t === "normal") {
                  setZoneName("Concourse Center");
                  setMaxOcc(20);
                  setDensityLimit(3.5);
                } else if (t === "danger") {
                  setZoneName("Danger Zone");
                  setMaxOcc(5);
                  setDensityLimit(1.5);
                } else if (t === "restricted") {
                  setZoneName("Restricted Area");
                  setMaxOcc(1);
                  setDensityLimit(0.5);
                } else if (t === "entry_exit") {
                  setZoneName("Main Exit Corridor");
                  setMaxOcc(15);
                  setDensityLimit(2.5);
                } else if (t === "high_density") {
                  setZoneName("High-Density Gathering");
                  setMaxOcc(40);
                  setDensityLimit(3.0);
                } else if (t === "emergency") {
                  setZoneName("Emergency Assembly");
                  setMaxOcc(20);
                  setDensityLimit(2.0);
                } else if (t === "medical") {
                  setZoneName("Medical Aid Zone");
                  setMaxOcc(10);
                  setDensityLimit(1.5);
                } else if (t === "queue") {
                  setZoneName("Queue Corridor");
                  setMaxOcc(25);
                  setDensityLimit(2.8);
                }
              }}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white"
            >
              <option value="normal">Normal</option>
              <option value="high_density">High Density</option>
              <option value="danger">Danger</option>
              <option value="restricted">Restricted</option>
              <option value="entry_exit">Entry/Exit</option>
              <option value="emergency">Emergency</option>
              <option value="medical">Medical</option>
              <option value="queue">Queue</option>
            </select>
            <input type="number" min="0.2" step="0.5" value={areaSqm} onChange={(e) => setAreaSqm(Number(e.target.value))} placeholder="Area m²" aria-label="Area in square meters" className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white" />
            <input type="number" min="1" value={maxOcc} onChange={(e) => setMaxOcc(Number(e.target.value))} placeholder="Max Occupancy" aria-label="Max Occupancy" className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white" />
            <input type="number" min="0.1" step="0.1" value={densityLimit} onChange={(e) => setDensityLimit(Number(e.target.value))} placeholder="Density Limit (p/m²)" aria-label="Density Limit" className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white" />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button type="submit" className="inline-flex items-center gap-1 rounded-lg bg-sky-600 hover:bg-sky-500 px-3 py-1.5 text-xs font-medium text-white">
              <Plus className="w-3.5 h-3.5" />{" "}
              {editingZoneId
                ? `Update Zone${points.length >= 3 ? ` (${points.length} pts)` : ""}`
                : `Save Zone ${points.length >= 3 ? `(${points.length} pts)` : "(Default Box)"}`}
            </button>
            {editingZoneId && (
              <button type="button" onClick={cancelEditZone} className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800">
                Cancel Edit
              </button>
            )}
          </div>
        </form>

        <form onSubmit={addTripwire} className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <ArrowUpDown className="w-4 h-4 text-amber-400" /> Save Entry/Exit Tripwire
          </h3>
          <input value={twName} onChange={(e) => setTwName(e.target.value)} placeholder="Tripwire Name" className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white" required />
          <button type="submit" className="inline-flex items-center gap-1 rounded-lg bg-amber-600 hover:bg-amber-500 px-3 py-1.5 text-xs font-medium text-white">
            <Plus className="w-3.5 h-3.5" /> Save Tripwire {points.length === 2 ? "(Drawn Line)" : "(Default Center Line)"}
          </button>
          {msg && <p className="text-xs text-emerald-300">{msg}</p>}
        </form>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <h3 className="text-sm font-semibold text-white mb-3">Live Zone Occupancy & Density</h3>
          <div className="space-y-2">
            {cameraZones.map((z) => {
              const zm = live?.zones.find((x) => x.zone_id === z.id);
              const occ = zm?.occupancy ?? 0;
              const pct = z.max_occupancy > 0 ? Math.round((occ / z.max_occupancy) * 100) : null;
              return (
                <div key={z.id} className="rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <span className="font-semibold text-white">{z.name}</span>{" "}
                      <span className="text-slate-400">({z.zone_type}{z.is_calibrated && z.area_sqm > 0 ? `, ${z.area_sqm} m²` : ", uncalibrated"})</span>
                    </div>
                    <div className="flex items-center gap-3">
                      <span>Occ: <strong className="text-white">{occ}</strong>/{z.max_occupancy}{pct !== null ? ` (${pct}%)` : ""}</span>
                      <span>Density: <strong className="text-sky-300">{z.is_calibrated && zm?.density_sqm !== null && zm?.density_sqm !== undefined ? `${zm.density_sqm.toFixed(2)}/m²` : "—"}</strong></span>
                      <button
                        type="button"
                        aria-label={`Edit zone ${z.name}`}
                        title={`Edit ${z.name}`}
                        onClick={() => startEditZone(z)}
                        className="text-sky-400 hover:text-sky-300"
                      >
                        <Pencil className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        aria-label={`Delete zone ${z.name}`}
                        title={`Delete ${z.name}`}
                        onClick={() => delZone(z.id)}
                        className="text-rose-400 hover:text-rose-300"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                  {zm && (
                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                      <span>Flow: {zm.dominant_flow_deg ?? 0}°</span>
                      <span>· Speed: {(zm.avg_speed ?? 0).toFixed(2)}</span>
                      <span>· In/Out: {zm.zone_entries ?? 0}/{zm.zone_exits ?? 0}</span>
                      <span>· Conf: {Math.round((zm.flow_confidence ?? 1) * 100)}%</span>
                      {zm.counterflow_detected && <span className="px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 font-semibold">Counterflow</span>}
                      {zm.persistent_congestion && <span className="px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-300 font-semibold">Congestion</span>}
                      {zm.bottleneck_detected && <span className="px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-300 font-semibold">Bottleneck</span>}
                      {zm.stationary_accumulation && <span className="px-1.5 py-0.5 rounded bg-sky-500/20 text-sky-300 font-semibold">Stationary</span>}
                    </div>
                  )}
                </div>
              );
            })}
            {cameraZones.length === 0 && <p className="text-xs text-slate-400">No zones configured yet.</p>}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <h3 className="text-sm font-semibold text-white mb-3">Live Tripwire Counts</h3>
          <div className="space-y-2">
            {cameraTripwires.map((tw) => {
              const tm = live?.tripwires.find((x) => x.tripwire_id === tw.id);
              return (
                <div key={tw.id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs">
                  <span className="font-semibold text-white">{tw.name}</span>
                  <div className="flex items-center gap-3">
                    <span className="text-emerald-300">IN: <strong>{tm?.entries ?? 0}</strong></span>
                    <span className="text-amber-300">OUT: <strong>{tm?.exits ?? 0}</strong></span>
                    <button onClick={() => delTripwire(tw.id)} className="text-rose-400 hover:text-rose-300"><Trash2 className="w-3.5 h-3.5" /></button>
                  </div>
                </div>
              );
            })}
            {cameraTripwires.length === 0 && <p className="text-xs text-slate-400">No tripwires configured yet.</p>}
          </div>
        </div>
      </div>
    </div>
  );
}
