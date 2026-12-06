import { useEffect, useState } from "react";
import { Building2, Plus, Trash2, Link2, ArrowUp, ArrowDown, Upload, ArrowLeft } from "lucide-react";
import type { CameraItem } from "./CameraWall";

export interface GroupSummary {
  id: string;
  name: string;
  kind: string;
  sort_order: number;
  floor_plan_image: string;
  area_m2: number | null;
  capacity_limit: number | null;
  effective_capacity: number;
  occupancy: number;
  utilization_pct: number;
  camera_count: number;
  online_count: number;
  status: "Normal" | "Warning" | "Critical" | "Offline";
}

interface GroupDashboardData {
  group: GroupSummary;
  cameras: CameraItem[];
  alerts: Array<{ id: string; alert_type: string; severity: string; explanation: string }>;
  incidents: Array<{ id: string; code: string; title: string; status: string }>;
  trend: Array<{ timestamp: string; occupancy: number }>;
  peak: number;
  average: number;
}

interface Props {
  token: string;
  activeVenueId?: string;
  selectedGroupId: string | null;
  onSelectGroup: (id: string | null) => void;
}

export function GroupsPanel({ token, activeVenueId = "", selectedGroupId, onSelectGroup }: Props) {
  const [groups, setGroups] = useState<GroupSummary[]>([]);
  const [allCameras, setAllCameras] = useState<CameraItem[]>([]);
  const [dashboard, setDashboard] = useState<GroupDashboardData | null>(null);

  const [newName, setNewName] = useState("");
  const [newKind, setNewKind] = useState<"floor" | "zone" | "area" | "building">("floor");
  const [newCap, setNewCap] = useState<string>("");

  const [linkModalGroup, setLinkModalGroup] = useState<GroupSummary | null>(null);
  const [checkedCamIds, setCheckedCamIds] = useState<Set<string>>(new Set());

  const authHeaders = { Authorization: `Bearer ${token}` };

  async function refreshOverview() {
    const vq = activeVenueId ? `?venue_id=${encodeURIComponent(activeVenueId)}` : "";
    const [oRes, cRes] = await Promise.all([
      fetch(`/api/v1/venue/overview${vq}`, { headers: authHeaders }),
      fetch(`/api/v1/cameras${vq}`, { headers: authHeaders }),
    ]);
    if (oRes.ok) {
      const o = await oRes.json();
      setGroups(o.groups || []);
    }
    if (cRes.ok) {
      const c = await cRes.json();
      setAllCameras(c.items || []);
    }
  }

  async function refreshDashboard(gid: string) {
    const res = await fetch(`/api/v1/groups/${gid}/dashboard`, { headers: authHeaders });
    if (res.ok) setDashboard(await res.json());
  }

  useEffect(() => {
    refreshOverview();
    if (selectedGroupId) refreshDashboard(selectedGroupId);
    const t = setInterval(() => {
      if (document.hidden) return;
      refreshOverview();
      if (selectedGroupId) refreshDashboard(selectedGroupId);
    }, 3000);
    return () => clearInterval(t);
  }, [token, selectedGroupId]);

  async function createGroup(e: React.FormEvent) {
    e.preventDefault();
    const res = await fetch("/api/v1/groups", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({
        name: newName,
        kind: newKind,
        sort_order: groups.length,
        capacity_limit: newCap ? Number(newCap) : null,
      }),
    });
    if (res.ok) {
      setNewName("");
      setNewCap("");
      await refreshOverview();
    }
  }

  async function deleteGroup(id: string) {
    await fetch(`/api/v1/groups/${id}`, { method: "DELETE", headers: authHeaders });
    if (selectedGroupId === id) onSelectGroup(null);
    await refreshOverview();
  }

  async function moveGroup(idx: number, dir: -1 | 1) {
    const next = idx + dir;
    if (next < 0 || next >= groups.length) return;
    const copy = [...groups];
    const [item] = copy.splice(idx, 1);
    copy.splice(next, 0, item);
    await fetch("/api/v1/groups/reorder", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ group_ids: copy.map((g) => g.id) }),
    });
    await refreshOverview();
  }

  function openLinkModal(g: GroupSummary) {
    setLinkModalGroup(g);
    setCheckedCamIds(new Set(allCameras.filter((c) => c.group_id === g.id).map((c) => c.id)));
  }

  async function saveLinkedCameras() {
    if (!linkModalGroup) return;
    await fetch(`/api/v1/groups/${linkModalGroup.id}/cameras`, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ camera_ids: Array.from(checkedCamIds) }),
    });
    setLinkModalGroup(null);
    await refreshOverview();
    if (selectedGroupId) await refreshDashboard(selectedGroupId);
  }

  async function assignCameraGroup(camId: string, groupId: string | null) {
    await fetch(`/api/v1/cameras/${camId}`, {
      method: "PATCH",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ group_id: groupId }),
    });
    await refreshOverview();
    if (selectedGroupId) await refreshDashboard(selectedGroupId);
  }

  async function uploadFloorPlan(gid: string, e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    await fetch(`/api/v1/groups/${gid}/floor-plan`, { method: "POST", headers: authHeaders, body: form });
    await refreshDashboard(gid);
  }

  if (selectedGroupId && dashboard) {
    const g = dashboard.group;
    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button onClick={() => onSelectGroup(null)} className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800">
              <ArrowLeft className="w-3.5 h-3.5" /> All Floors / Groups
            </button>
            <div>
              <h2 className="text-lg font-semibold text-white">{g.name} <span className="text-xs uppercase text-sky-300">({g.kind})</span></h2>
              <p className="text-xs text-slate-400">Status: {g.status} · {g.online_count}/{g.camera_count} cameras online</p>
            </div>
          </div>
          <label className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800 cursor-pointer">
            <Upload className="w-3.5 h-3.5" /> Upload Floor Plan
            <input type="file" accept=".png,.jpg,.jpeg,.webp" onChange={(e) => uploadFloorPlan(g.id, e)} className="hidden" />
          </label>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="text-xs text-slate-400">Group Occupancy</div>
            <div className="text-2xl font-semibold text-white">{g.occupancy} / {g.effective_capacity}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="text-xs text-slate-400">Utilization</div>
            <div className="text-2xl font-semibold text-emerald-400">{g.utilization_pct}%</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="text-xs text-slate-400">Peak / Average</div>
            <div className="text-2xl font-semibold text-white">{dashboard.peak} / {dashboard.average}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="text-xs text-slate-400">Alerts / Incidents</div>
            <div className="text-2xl font-semibold text-amber-300">{dashboard.alerts.length} / {dashboard.incidents.length}</div>
          </div>
        </div>

        {g.floor_plan_image && (
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="text-xs font-semibold text-white mb-2">Floor Plan</div>
            <div className="relative max-h-72 overflow-hidden rounded-lg border border-slate-800">
              <img src={`/api/v1/media/${g.floor_plan_image}?token=${encodeURIComponent(token)}`} alt="Floor Plan" className="w-full object-contain max-h-72" />
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {dashboard.cameras.map((cam) => (
            <div key={cam.id} className="rounded-xl border border-slate-800 bg-slate-900/70 overflow-hidden">
              <div className="px-4 py-2 border-b border-slate-800 flex justify-between text-xs">
                <span className="font-semibold text-white">{cam.name}</span>
                <span className="text-emerald-300">{cam.tracks_count} ppl · {cam.fps} fps</span>
              </div>
              <div className="aspect-video bg-slate-950 flex items-center justify-center">
                {cam.status === "online" ? (
                  <img src={`/api/v1/cameras/${cam.id}/stream?boxes=1&token=${encodeURIComponent(token)}`} alt={cam.name} className="w-full h-full object-contain" />
                ) : (
                  <span className="text-xs text-slate-500">Camera {cam.status}</span>
                )}
              </div>
            </div>
          ))}
          {dashboard.cameras.length === 0 && (
            <div className="col-span-full rounded-xl border border-dashed border-slate-800 p-8 text-center text-xs text-slate-400">
              No cameras linked to this floor/group yet.
            </div>
          )}
        </div>
      </div>
    );
  }

  const unassigned = allCameras.filter((c) => !c.group_id);

  return (
    <div className="space-y-6">
      <form onSubmit={createGroup} className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <Building2 className="w-4 h-4 text-sky-400" /> Create Building / Floor / Group
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-2">
          <input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="e.g. 1st Floor" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" required />
          <select value={newKind} onChange={(e) => setNewKind(e.target.value as "floor" | "zone" | "area" | "building")} className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white">
            <option value="floor">Floor</option>
            <option value="building">Building</option>
            <option value="zone">Zone</option>
            <option value="area">Area</option>
          </select>
          <input type="number" min={1} value={newCap} onChange={(e) => setNewCap(e.target.value)} placeholder="Capacity (optional)" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          <button type="submit" className="inline-flex items-center justify-center gap-1 rounded-lg bg-sky-600 hover:bg-sky-500 px-3 py-2 text-xs font-medium text-white">
            <Plus className="w-3.5 h-3.5" /> Create Group
          </button>
        </div>
      </form>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {groups.map((g, idx) => (
          <div
            key={g.id}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              const camId = e.dataTransfer.getData("text/camera-id");
              if (camId) assignCameraGroup(camId, g.id);
            }}
            className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3 hover:border-sky-500/40"
          >
            <div className="flex items-start justify-between gap-2">
              <button onClick={() => onSelectGroup(g.id)} className="text-left">
                <div className="text-sm font-semibold text-white hover:text-sky-300">{g.name}</div>
                <div className="text-[11px] uppercase text-slate-400">{g.kind} · {g.online_count}/{g.camera_count} online</div>
              </button>
              <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${g.status === "Critical" ? "bg-rose-500/20 text-rose-300" : g.status === "Warning" ? "bg-amber-500/20 text-amber-300" : g.status === "Offline" ? "bg-slate-800 text-slate-400" : "bg-emerald-500/20 text-emerald-300"}`}>
                {g.status}
              </span>
            </div>

            <div>
              <div className="flex justify-between text-xs text-slate-300 mb-1">
                <span>Occupancy: <strong>{g.occupancy}</strong> / {g.effective_capacity}</span>
                <span>{g.utilization_pct}%</span>
              </div>
              <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                <div
                  style={{ width: `${Math.min(100, g.utilization_pct)}%` }}
                  className={`h-full ${g.status === "Critical" ? "bg-rose-500" : g.status === "Warning" ? "bg-amber-500" : "bg-emerald-500"}`}
                />
              </div>
            </div>

            <div className="flex items-center justify-between pt-1 border-t border-slate-800 text-xs">
              <button onClick={() => openLinkModal(g)} className="inline-flex items-center gap-1 text-sky-300 hover:text-sky-200">
                <Link2 className="w-3.5 h-3.5" /> Link Cameras
              </button>
              <div className="flex items-center gap-1">
                <button onClick={() => moveGroup(idx, -1)} className="p-1 text-slate-400 hover:text-white"><ArrowUp className="w-3.5 h-3.5" /></button>
                <button onClick={() => moveGroup(idx, 1)} className="p-1 text-slate-400 hover:text-white"><ArrowDown className="w-3.5 h-3.5" /></button>
                <button onClick={() => deleteGroup(g.id)} className="p-1 text-rose-400 hover:text-rose-300"><Trash2 className="w-3.5 h-3.5" /></button>
              </div>
            </div>
          </div>
        ))}
      </div>

      {unassigned.length > 0 && (
        <div
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            const camId = e.dataTransfer.getData("text/camera-id");
            if (camId) assignCameraGroup(camId, null);
          }}
          className="rounded-xl border border-dashed border-slate-800 p-4 space-y-2"
        >
          <div className="text-xs font-semibold text-slate-400">Unassigned Cameras (drag onto a group card above, or use Link Cameras)</div>
          <div className="flex flex-wrap gap-2">
            {unassigned.map((c) => (
              <div
                key={c.id}
                draggable
                onDragStart={(e) => e.dataTransfer.setData("text/camera-id", c.id)}
                className="cursor-grab rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
              >
                {c.name} ({c.tracks_count} ppl)
              </div>
            ))}
          </div>
        </div>
      )}

      {linkModalGroup && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-6 space-y-4">
            <h3 className="text-sm font-semibold text-white">Link Cameras to {linkModalGroup.name}</h3>
            <div className="space-y-2 max-h-64 overflow-y-auto">
              {allCameras.map((c) => (
                <label key={c.id} className="flex items-center gap-2 text-xs text-slate-200 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={checkedCamIds.has(c.id)}
                    onChange={(e) => {
                      const next = new Set(checkedCamIds);
                      if (e.target.checked) next.add(c.id);
                      else next.delete(c.id);
                      setCheckedCamIds(next);
                    }}
                  />
                  <span>{c.name} ({c.source_type})</span>
                </label>
              ))}
            </div>
            <div className="flex justify-end gap-2">
              <button onClick={() => setLinkModalGroup(null)} className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300">Cancel</button>
              <button onClick={saveLinkedCameras} className="rounded-lg bg-sky-600 hover:bg-sky-500 px-4 py-1.5 text-xs font-medium text-white">Save Links</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
