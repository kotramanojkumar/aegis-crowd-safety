import { useEffect, useState } from "react";
import { IncidentPlaybookDrawer } from "./IncidentPlaybookDrawer";
import { IncidentDispatchDrawer } from "./IncidentDispatchDrawer";
import {
  ShieldAlert,
  Plus,
  FileText,
  Paperclip,
  Search,
  CheckCircle2,
  UserCheck,
  ArrowUpRight,
  AlertTriangle,
  Activity,
  Clock,
} from "lucide-react";

interface IncidentEvent {
  id: string;
  event_type: string;
  actor_label: string;
  note: string;
  attachment_key: string;
  created_at: string;
}

interface IncidentItem {
  id: string;
  code: string;
  alert_id?: string | null;
  venue_id?: string | null;
  camera_id?: string | null;
  zone_id?: string | null;
  title: string;
  incident_type: string;
  severity: string;
  status: string;
  summary: string;
  atzri_score?: number | null;
  contributing_factors?: string[];
  signal_confidence?: number | null;
  signal_freshness?: string;
  assigned_to?: string;
  escalation_level?: number;
  resolution_summary?: string;
  version?: number;
  created_at: string;
  updated_at?: string | null;
  acknowledged_at?: string | null;
  resolved_at?: string | null;
  closed_at?: string | null;
  events?: IncidentEvent[];
}

interface IncidentStats {
  total: number;
  open: number;
  escalated: number;
  by_status: Record<string, number>;
  by_severity: Record<string, number>;
  by_category: Record<string, number>;
  avg_mtta_sec: number | null;
  avg_mttr_sec: number | null;
}

interface VenueOption {
  id: string;
  name: string;
}

const TRANSITIONS: Record<string, string[]> = {
  created: ["acknowledged", "closed"],
  acknowledged: ["assigned", "in_progress", "resolved"],
  assigned: ["in_progress", "resolved"],
  in_progress: ["resolved"],
  resolved: ["closed", "in_progress"],
  closed: [],
};

const CATEGORIES = [
  "manual",
  "overcrowding",
  "intrusion",
  "dwell",
  "abnormal_motion",
  "fall",
  "fight",
  "abandoned_object",
  "fire_smoke",
];

function formatDuration(sec: number | null | undefined): string {
  if (sec === null || sec === undefined) return "—";
  if (sec < 60) return `${Math.round(sec)}s`;
  const mins = Math.floor(sec / 60);
  const rem = Math.round(sec % 60);
  return `${mins}m ${rem}s`;
}

function severityBadge(sev: string): string {
  if (sev === "critical") return "bg-rose-500/20 text-rose-300 border-rose-500/40";
  if (sev === "warning") return "bg-amber-500/20 text-amber-300 border-amber-500/40";
  return "bg-sky-500/20 text-sky-300 border-sky-500/40";
}

export function IncidentsPanel({ token, activeVenueId = "" }: { token: string; activeVenueId?: string }) {
  const [items, setItems] = useState<IncidentItem[]>([]);
  const [stats, setStats] = useState<IncidentStats | null>(null);
  const [venues, setVenues] = useState<VenueOption[]>([]);
  const [selected, setSelected] = useState<IncidentItem | null>(null);

  // Filters
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [venueFilter, setVenueFilter] = useState(activeVenueId);
  const [zoneFilter, setZoneFilter] = useState("");
  const [view, setView] = useState<"board" | "list">("board");

  // Create form
  const [title, setTitle] = useState("");
  const [incidentType, setIncidentType] = useState("manual");
  const [severity, setSeverity] = useState("warning");
  const [venueId, setVenueId] = useState("");
  const [zoneId, setZoneId] = useState("");
  const [summary, setSummary] = useState("");

  // Action forms
  const [assigneeInput, setAssigneeInput] = useState("");
  const [resolutionInput, setResolutionInput] = useState("");
  const [noteText, setNoteText] = useState("");
  const [noteFile, setNoteFile] = useState<File | null>(null);
  const [errorMsg, setErrorMsg] = useState("");

  const authHeaders = { Authorization: `Bearer ${token}` };

  async function refresh() {
    const params = new URLSearchParams();
    if (search.trim()) params.set("q", search.trim());
    if (statusFilter) params.set("status", statusFilter);
    if (severityFilter) params.set("severity", severityFilter);
    if (categoryFilter) params.set("category", categoryFilter);
    if (venueFilter) params.set("venue_id", venueFilter);
    if (zoneFilter.trim()) params.set("zone_id", zoneFilter.trim());
    const qs = params.toString() ? `?${params.toString()}` : "";

    const statsQs = venueFilter ? `?venue_id=${encodeURIComponent(venueFilter)}` : "";
    const [listRes, statsRes] = await Promise.all([
      fetch(`/api/v1/incidents${qs}`, { headers: authHeaders }),
      fetch(`/api/v1/incidents/stats${statsQs}`, { headers: authHeaders }),
    ]);
    if (listRes.ok) setItems((await listRes.json()).items || []);
    if (statsRes.ok) setStats(await statsRes.json());
  }

  async function loadVenues() {
    try {
      const res = await fetch("/api/v1/venues", { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        setVenues(data.items || []);
      }
    } catch {
      // Optional multi-venue list
    }
  }

  async function loadDetail(id: string) {
    setErrorMsg("");
    const res = await fetch(`/api/v1/incidents/${id}`, { headers: authHeaders });
    if (res.ok) {
      const detail: IncidentItem = await res.json();
      setSelected(detail);
      setAssigneeInput(detail.assigned_to || "");
    }
  }

  useEffect(() => {
    loadVenues();
  }, [token]);

  useEffect(() => {
    refresh();
  }, [token, search, statusFilter, severityFilter, categoryFilter, venueFilter, zoneFilter]);

  async function createIncident(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg("");
    const res = await fetch("/api/v1/incidents", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({
        title,
        incident_type: incidentType,
        severity,
        venue_id: venueId || null,
        zone_id: zoneId.trim() || null,
        summary,
      }),
    });
    if (res.ok) {
      const created = await res.json();
      setTitle("");
      setSummary("");
      setZoneId("");
      setSelected(created);
      await refresh();
    } else {
      const err = await res.json().catch(() => ({ detail: "Failed to create incident" }));
      setErrorMsg(err.detail || "Failed to create incident");
    }
  }

  async function postAction(url: string, body: Record<string, unknown>) {
    setErrorMsg("");
    const res = await fetch(url, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (res.ok) {
      const updated = await res.json();
      setSelected(updated);
      await refresh();
      return true;
    }
    const err = await res.json().catch(() => ({ detail: "Action failed" }));
    setErrorMsg(err.detail || "Action failed");
    return false;
  }

  async function transition(id: string, to_status: string) {
    await postAction(`/api/v1/incidents/${id}/transition`, {
      to_status,
      expected_version: selected?.version ?? null,
    });
  }

  async function handleAcknowledge(inc: IncidentItem) {
    await postAction(`/api/v1/incidents/${inc.id}/acknowledge`, {
      note: "Acknowledged from Command Center",
      expected_version: inc.version ?? null,
    });
  }

  async function handleAssign(e: React.FormEvent) {
    e.preventDefault();
    if (!selected || !assigneeInput.trim()) return;
    await postAction(`/api/v1/incidents/${selected.id}/assign`, {
      assigned_to: assigneeInput.trim(),
      expected_version: selected.version ?? null,
    });
  }

  async function handleEscalate(inc: IncidentItem) {
    await postAction(`/api/v1/incidents/${inc.id}/escalate`, {
      reason: "Escalated from Command Center",
      upgrade_severity: "critical",
      expected_version: inc.version ?? null,
    });
  }

  async function handleResolve(e: React.FormEvent) {
    e.preventDefault();
    if (!selected || !resolutionInput.trim()) return;
    const ok = await postAction(`/api/v1/incidents/${selected.id}/resolve`, {
      resolution_summary: resolutionInput.trim(),
      expected_version: selected.version ?? null,
    });
    if (ok) setResolutionInput("");
  }

  async function addNote(e: React.FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setErrorMsg("");
    const form = new FormData();
    form.append("note", noteText);
    if (noteFile) form.append("file", noteFile);
    const res = await fetch(`/api/v1/incidents/${selected.id}/notes`, {
      method: "POST",
      headers: authHeaders,
      body: form,
    });
    if (res.ok) {
      setNoteText("");
      setNoteFile(null);
      await loadDetail(selected.id);
    } else {
      const err = await res.json().catch(() => ({ detail: "Failed to post note" }));
      setErrorMsg(err.detail || "Failed to post note");
    }
  }

  async function downloadPdf(inc: IncidentItem) {
    const res = await fetch(`/api/v1/incidents/${inc.id}/report.pdf`, { headers: authHeaders });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${inc.code}.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const columns = ["created", "acknowledged", "assigned", "in_progress", "resolved", "closed"];

  return (
    <div className="space-y-6">
      {/* KPI Overview Cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
          <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
            <Activity className="w-3.5 h-3.5 text-sky-400" /> Total Incidents
          </div>
          <div className="text-xl font-bold text-white mt-1">{stats?.total ?? items.length}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
          <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
            <ShieldAlert className="w-3.5 h-3.5 text-amber-400" /> Open Active
          </div>
          <div className="text-xl font-bold text-amber-300 mt-1">{stats?.open ?? 0}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
          <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
            <AlertTriangle className="w-3.5 h-3.5 text-rose-400" /> Critical
          </div>
          <div className="text-xl font-bold text-rose-300 mt-1">{stats?.by_severity?.critical ?? 0}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
          <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
            <ArrowUpRight className="w-3.5 h-3.5 text-orange-400" /> Escalated
          </div>
          <div className="text-xl font-bold text-orange-300 mt-1">{stats?.escalated ?? 0}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
          <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
            <Clock className="w-3.5 h-3.5 text-emerald-400" /> Avg MTTA
          </div>
          <div className="text-xl font-bold text-emerald-300 mt-1">{formatDuration(stats?.avg_mtta_sec)}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
          <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
            <CheckCircle2 className="w-3.5 h-3.5 text-teal-400" /> Avg MTTR
          </div>
          <div className="text-xl font-bold text-teal-300 mt-1">{formatDuration(stats?.avg_mttr_sec)}</div>
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-200 flex items-center justify-between">
          <span>{errorMsg}</span>
          <button onClick={() => setErrorMsg("")} className="text-rose-300 hover:text-white underline">Dismiss</button>
        </div>
      )}

      {/* Manual Incident Form */}
      <form onSubmit={createIncident} className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <ShieldAlert className="w-4 h-4 text-rose-400" /> Log Manual Incident
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-6 gap-2">
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Incident Title"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white md:col-span-2"
            required
          />
          <select
            value={incidentType}
            onChange={(e) => setIncidentType(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>{c.replace("_", " ")}</option>
            ))}
          </select>
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="info">Info</option>
            <option value="warning">Warning</option>
            <option value="critical">Critical</option>
          </select>
          <input
            value={zoneId}
            onChange={(e) => setZoneId(e.target.value)}
            placeholder="Zone ID (optional)"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          />
          <button type="submit" className="inline-flex items-center justify-center gap-1 rounded-lg bg-rose-600 hover:bg-rose-500 px-3 py-2 text-xs font-medium text-white">
            <Plus className="w-3.5 h-3.5" /> Create Incident
          </button>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
          {venues.length > 0 && (
            <select
              value={venueId}
              onChange={(e) => setVenueId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            >
              <option value="">All / Default Venue</option>
              {venues.map((v) => (
                <option key={v.id} value={v.id}>{v.name}</option>
              ))}
            </select>
          )}
          <input
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            placeholder="Summary & initial context (no biometric/frame data)"
            className={`rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white ${venues.length > 0 ? "md:col-span-2" : "md:col-span-3"}`}
          />
        </div>
      </form>

      {/* Filters & View Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search code, title, summary..."
              className="pl-8 pr-3 py-1.5 rounded-lg border border-slate-700 bg-slate-900 text-xs text-white"
            />
          </div>
          <select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="">All Statuses</option>
            {columns.map((c) => (
              <option key={c} value={c}>{c.replace("_", " ")}</option>
            ))}
          </select>
          <select
            aria-label="Filter by severity"
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="">All Severities</option>
            <option value="critical">Critical</option>
            <option value="warning">Warning</option>
            <option value="info">Info</option>
          </select>
          <select
            aria-label="Filter by category"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="">All Categories</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>{c.replace("_", " ")}</option>
            ))}
          </select>
          {venues.length > 0 && (
            <select
              aria-label="Filter by venue"
              value={venueFilter}
              onChange={(e) => setVenueFilter(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
            >
              <option value="">All Venues</option>
              {venues.map((v) => (
                <option key={v.id} value={v.id}>{v.name}</option>
              ))}
            </select>
          )}
          <input
            value={zoneFilter}
            onChange={(e) => setZoneFilter(e.target.value)}
            placeholder="Zone ID filter..."
            className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white w-32"
          />
        </div>
        <div className="flex gap-2 text-xs">
          <button onClick={() => setView("board")} className={`px-3 py-1.5 rounded-lg border ${view === "board" ? "border-emerald-500 text-emerald-300 bg-emerald-500/10" : "border-slate-700 text-slate-300"}`}>Kanban</button>
          <button onClick={() => setView("list")} className={`px-3 py-1.5 rounded-lg border ${view === "list" ? "border-emerald-500 text-emerald-300 bg-emerald-500/10" : "border-slate-700 text-slate-300"}`}>List</button>
        </div>
      </div>

      {/* Kanban or List */}
      {view === "board" ? (
        <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-6 gap-3">
          {columns.map((col) => (
            <div key={col} className="rounded-xl border border-slate-800 bg-slate-900/50 p-3 space-y-2">
              <div className="text-[11px] font-semibold uppercase text-slate-400 flex items-center justify-between">
                <span>{col.replace("_", " ")}</span>
                <span className="text-slate-500">{items.filter((i) => i.status === col).length}</span>
              </div>
              {items.filter((i) => i.status === col).map((inc) => (
                <button
                  key={inc.id}
                  onClick={() => loadDetail(inc.id)}
                  className={`w-full text-left rounded-lg border p-2.5 space-y-1.5 transition ${
                    selected?.id === inc.id
                      ? "border-emerald-500 bg-slate-950"
                      : "border-slate-800 bg-slate-950/80 hover:border-emerald-500/50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="text-[10px] text-slate-400">{inc.code}</span>
                    <span className={`text-[10px] px-1.5 py-0.5 rounded border ${severityBadge(inc.severity)}`}>
                      {inc.severity}
                    </span>
                  </div>
                  <div className="text-xs font-medium text-white line-clamp-2">{inc.title}</div>
                  <div className="flex flex-wrap items-center gap-1.5 text-[10px] text-slate-400">
                    <span className="uppercase">{inc.incident_type}</span>
                    {inc.assigned_to && <span className="text-sky-300">· {inc.assigned_to}</span>}
                    {(inc.escalation_level ?? 0) > 0 && (
                      <span className="text-orange-300 font-semibold">· L{inc.escalation_level}</span>
                    )}
                    {inc.atzri_score !== null && inc.atzri_score !== undefined && (
                      <span className="text-amber-300">· ATZRI {Math.round(inc.atzri_score)}</span>
                    )}
                  </div>
                </button>
              ))}
            </div>
          ))}
        </div>
      ) : (
        <div className="space-y-2">
          {items.length === 0 && (
            <div className="rounded-xl border border-dashed border-slate-800 p-6 text-center text-xs text-slate-400">
              No incidents match the current filters.
            </div>
          )}
          {items.map((inc) => (
            <button
              type="button"
              key={inc.id}
              onClick={() => loadDetail(inc.id)}
              className="w-full text-left cursor-pointer rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs hover:border-emerald-500/50 focus:outline-none focus:ring-2 focus:ring-emerald-500"
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-white">{inc.code}</span>
                <span className={`px-1.5 py-0.5 rounded border text-[10px] uppercase ${severityBadge(inc.severity)}`}>
                  {inc.severity}
                </span>
                <span className="text-slate-200">{inc.title}</span>
                <span className="text-slate-400">({inc.incident_type})</span>
                {inc.assigned_to && <span className="text-sky-300">Assigned: {inc.assigned_to}</span>}
                {(inc.escalation_level ?? 0) > 0 && (
                  <span className="text-orange-300 font-medium">Escalation L{inc.escalation_level}</span>
                )}
              </div>
              <span className="uppercase text-amber-300 font-medium">{inc.status.replace("_", " ")}</span>
            </button>
          ))}
        </div>
      )}

      {/* Incident Details Drawer */}
      {selected && (
        <div className="rounded-xl border border-slate-700 bg-slate-900 p-5 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
                <span className="font-semibold text-white">{selected.code}</span>
                <span className={`px-1.5 py-0.5 rounded border text-[10px] uppercase ${severityBadge(selected.severity)}`}>
                  {selected.severity}
                </span>
                <span>Category: <strong className="text-slate-200">{selected.incident_type}</strong></span>
                <span>Status: <strong className="text-white uppercase">{selected.status.replace("_", " ")}</strong></span>
                <span>v{selected.version ?? 1}</span>
                {(selected.escalation_level ?? 0) > 0 && (
                  <span className="text-orange-300 font-semibold">Escalation Level {selected.escalation_level}</span>
                )}
              </div>
              <h3 className="text-base font-semibold text-white">{selected.title}</h3>
              {selected.summary && <p className="text-xs text-slate-300">{selected.summary}</p>}
              <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-400 pt-1">
                {selected.venue_id && <span>Venue: <strong className="text-slate-200">{selected.venue_id}</strong></span>}
                {selected.zone_id && <span>Zone: <strong className="text-slate-200">{selected.zone_id}</strong></span>}
                {selected.camera_id && <span>Camera: <strong className="text-slate-200">{selected.camera_id}</strong></span>}
                <span>Assigned: <strong className="text-sky-300">{selected.assigned_to || "Unassigned"}</strong></span>
                {selected.atzri_score !== null && selected.atzri_score !== undefined && (
                  <span>ATZRI: <strong className="text-amber-300">{selected.atzri_score}</strong></span>
                )}
                {selected.signal_confidence !== null && selected.signal_confidence !== undefined && (
                  <span>Confidence: <strong className="text-emerald-300">{Math.round(selected.signal_confidence * 100)}%</strong></span>
                )}
                <span>Freshness: <strong className="text-slate-200">{selected.signal_freshness || "unknown"}</strong></span>
              </div>
              {selected.contributing_factors && selected.contributing_factors.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {selected.contributing_factors.map((f, idx) => (
                    <span key={idx} className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-slate-300">
                      {f}
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {selected.status === "created" && (
                <button
                  onClick={() => handleAcknowledge(selected)}
                  className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-xs font-medium text-white"
                >
                  <CheckCircle2 className="w-3.5 h-3.5" /> Acknowledge
                </button>
              )}
              {selected.status !== "closed" && selected.status !== "resolved" && (
                <button
                  onClick={() => handleEscalate(selected)}
                  className="inline-flex items-center gap-1 rounded-lg bg-orange-600/20 border border-orange-500/40 px-3 py-1.5 text-xs text-orange-300 hover:bg-orange-600/30"
                >
                  <ArrowUpRight className="w-3.5 h-3.5" /> Escalate
                </button>
              )}
              {(TRANSITIONS[selected.status] || []).map((next) => (
                <button
                  key={next}
                  onClick={() => transition(selected.id, next)}
                  className="rounded-lg bg-emerald-600/20 border border-emerald-500/40 px-2.5 py-1.5 text-xs text-emerald-300 hover:bg-emerald-600/30"
                >
                  Move to {next.replace("_", " ")}
                </button>
              ))}
              <button
                onClick={() => downloadPdf(selected)}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
              >
                <FileText className="w-3.5 h-3.5 text-sky-400" /> PDF Report
              </button>
            </div>
          </div>

          {selected.resolution_summary && (
            <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-200">
              <strong>Resolution Summary:</strong> {selected.resolution_summary}
            </div>
          )}

          {/* Assignment & Resolution Controls */}
          {selected.status !== "closed" && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 border-t border-slate-800 pt-3">
              <form onSubmit={handleAssign} className="flex items-center gap-2">
                <input
                  value={assigneeInput}
                  onChange={(e) => setAssigneeInput(e.target.value)}
                  placeholder="Assign operator or responder..."
                  className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                  required
                />
                <button type="submit" className="inline-flex items-center gap-1 rounded-lg bg-sky-600 hover:bg-sky-500 px-3 py-1.5 text-xs text-white">
                  <UserCheck className="w-3.5 h-3.5" /> Assign
                </button>
              </form>
              {selected.status !== "resolved" && (
                <form onSubmit={handleResolve} className="flex items-center gap-2">
                  <input
                    value={resolutionInput}
                    onChange={(e) => setResolutionInput(e.target.value)}
                    placeholder="Resolution summary..."
                    className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                    required
                  />
                  <button type="submit" className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-xs text-white">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Resolve
                  </button>
                </form>
              )}
            </div>
          )}

          {/* Playbook Engine Integration */}
          <IncidentPlaybookDrawer token={token} incidentId={selected.id} />

          {/* Responder Dispatch Integration */}
          <IncidentDispatchDrawer token={token} incidentId={selected.id} />

          {/* Timeline */}
          <div className="border-t border-slate-800 pt-3 space-y-2">
            <div className="text-xs font-semibold text-slate-300">Timeline & Audit History</div>
            {(selected.events || []).map((ev) => (
              <div key={ev.id} className="text-xs text-slate-300 flex flex-wrap items-center justify-between gap-2 bg-slate-950/60 rounded px-3 py-1.5">
                <div>
                  <span className="text-emerald-300 font-medium">{ev.actor_label}</span>{" "}
                  <span className="text-slate-400">({ev.event_type})</span>: {ev.note}
                </div>
                <div className="flex items-center gap-3 text-[11px] text-slate-500">
                  {ev.created_at && <span>{new Date(ev.created_at).toLocaleString()}</span>}
                  {ev.attachment_key && (
                    <a href={`/api/v1/media/${ev.attachment_key}?token=${encodeURIComponent(token)}`} target="_blank" rel="noreferrer" className="text-sky-400 underline">
                      Attachment
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>

          <form onSubmit={addNote} className="flex flex-wrap items-center gap-2 pt-2">
            <input value={noteText} onChange={(e) => setNoteText(e.target.value)} placeholder="Add timeline note..." className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white" required />
            <label className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-slate-300 cursor-pointer">
              <Paperclip className="w-3.5 h-3.5" /> {noteFile ? noteFile.name : "Attach (.txt/.pdf)"}
              <input type="file" accept=".txt,.pdf" onChange={(e) => setNoteFile(e.target.files?.[0] || null)} className="hidden" />
            </label>
            <button type="submit" className="rounded-lg bg-sky-600 hover:bg-sky-500 px-3 py-1.5 text-xs text-white">Post Note</button>
          </form>
        </div>
      )}
    </div>
  );
}
