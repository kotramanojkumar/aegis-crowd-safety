import { useEffect, useState } from "react";
import {
  BookOpen,
  Plus,
  CheckCircle2,
  Power,
  Edit3,
  AlertTriangle,
  Activity,
  Clock,
  ShieldCheck,
  Trash2,
} from "lucide-react";

interface PlaybookStep {
  id?: string;
  step_order?: number;
  title: string;
  instruction: string;
  responsible_role: string;
  requires_approval: boolean;
  estimated_minutes: number;
}

interface PlaybookItem {
  id: string;
  code: string;
  name: string;
  description: string;
  incident_category: string;
  severity: string;
  venue_id: string | null;
  is_default_template: boolean;
  is_active: boolean;
  active_version: number;
  escalation_minutes: number;
  reminder_minutes: number;
  steps: PlaybookStep[];
}

interface PlaybookAnalytics {
  total_executions: number;
  active_executions: number;
  completed_executions: number;
  escalated_executions: number;
  avg_initiation_sec: number | null;
  avg_action_ack_sec: number | null;
  avg_action_completion_sec: number | null;
  avg_completion_pct: number;
  blocked_actions: number;
  skipped_actions: number;
  avg_incident_resolution_sec: number | null;
}

interface VenueOption {
  id: string;
  name: string;
}

const CATEGORIES = [
  "overcrowding",
  "exit_congestion",
  "counterflow",
  "bottleneck",
  "intrusion",
  "abnormal_motion",
  "environmental_risk",
  "camera_failure",
  "medical_assistance",
  "critical_multi_zone",
  "manual",
];

const ROLES = ["operator", "supervisor", "security", "medical", "technical"];

export function PlaybooksPanel({ token, activeVenueId = "" }: { token: string; activeVenueId?: string }) {
  const [playbooks, setPlaybooks] = useState<PlaybookItem[]>([]);
  const [analytics, setAnalytics] = useState<PlaybookAnalytics | null>(null);
  const [venues, setVenues] = useState<VenueOption[]>([]);
  const [categoryFilter, setCategoryFilter] = useState("");
  const [venueFilter, setVenueFilter] = useState(activeVenueId);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [showEditor, setShowEditor] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  // Editor form state
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("overcrowding");
  const [severity, setSeverity] = useState("all");
  const [venueId, setVenueId] = useState("");
  const [escalationMinutes, setEscalationMinutes] = useState(5);
  const [reminderMinutes, setReminderMinutes] = useState(3);
  const [notes, setNotes] = useState("Initial version");
  const [steps, setSteps] = useState<PlaybookStep[]>([
    {
      title: "Verify zone telemetry & sensor freshness",
      instruction: "Confirm camera feed health and ATZRI contributing factors.",
      responsible_role: "operator",
      requires_approval: false,
      estimated_minutes: 2,
    },
  ]);

  const authHeaders = { Authorization: `Bearer ${token}` };

  async function refresh() {
    const params = new URLSearchParams();
    if (categoryFilter) params.set("category", categoryFilter);
    if (venueFilter) params.set("venue_id", venueFilter);
    const qs = params.toString() ? `?${params.toString()}` : "";
    const [pbRes, anRes] = await Promise.all([
      fetch(`/api/v1/playbooks${qs}`, { headers: authHeaders }),
      fetch(`/api/v1/playbooks/analytics${venueFilter ? `?venue_id=${encodeURIComponent(venueFilter)}` : ""}`, {
        headers: authHeaders,
      }),
    ]);
    if (pbRes.ok) setPlaybooks((await pbRes.json()).items || []);
    if (anRes.ok) setAnalytics(await anRes.json());
  }

  async function loadVenues() {
    try {
      const res = await fetch("/api/v1/venues", { headers: authHeaders });
      if (res.ok) setVenues((await res.json()).items || []);
    } catch {
      // Optional multi-venue list
    }
  }

  useEffect(() => {
    loadVenues();
  }, [token]);

  useEffect(() => {
    refresh();
  }, [token, categoryFilter, venueFilter]);

  function openNewEditor() {
    setEditingId(null);
    setCode("");
    setName("");
    setDescription("");
    setCategory("overcrowding");
    setSeverity("all");
    setVenueId("");
    setEscalationMinutes(5);
    setReminderMinutes(3);
    setNotes("Initial version");
    setSteps([
      {
        title: "Verify zone telemetry & sensor freshness",
        instruction: "Confirm camera feed health and ATZRI contributing factors.",
        responsible_role: "operator",
        requires_approval: false,
        estimated_minutes: 2,
      },
    ]);
    setErrorMsg("");
    setShowEditor(true);
  }

  function openEditPlaybook(pb: PlaybookItem) {
    setEditingId(pb.id);
    setCode(pb.code);
    setName(pb.name);
    setDescription(pb.description);
    setCategory(pb.incident_category);
    setSeverity(pb.severity);
    setVenueId(pb.venue_id || "");
    setEscalationMinutes(pb.escalation_minutes);
    setReminderMinutes(pb.reminder_minutes);
    setNotes(`v${pb.active_version + 1} revision`);
    setSteps(
      pb.steps.length > 0
        ? pb.steps.map((s) => ({
            title: s.title,
            instruction: s.instruction,
            responsible_role: s.responsible_role,
            requires_approval: s.requires_approval,
            estimated_minutes: s.estimated_minutes,
          }))
        : [
            {
              title: "Assess situation",
              instruction: "",
              responsible_role: "operator",
              requires_approval: false,
              estimated_minutes: 3,
            },
          ]
    );
    setErrorMsg("");
    setShowEditor(true);
  }

  async function savePlaybook(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg("");
    const url = editingId ? `/api/v1/playbooks/${editingId}` : "/api/v1/playbooks";
    const method = editingId ? "PUT" : "POST";
    const payload = editingId
      ? {
          name,
          description,
          incident_category: category,
          severity,
          escalation_minutes: escalationMinutes,
          reminder_minutes: reminderMinutes,
          notes,
          steps,
        }
      : {
          code: code.trim() || null,
          name,
          description,
          incident_category: category,
          severity,
          venue_id: venueId || null,
          escalation_minutes: escalationMinutes,
          reminder_minutes: reminderMinutes,
          notes,
          steps,
        };

    const res = await fetch(url, {
      method,
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      setShowEditor(false);
      await refresh();
    } else {
      const err = await res.json().catch(() => ({ detail: "Failed to save playbook" }));
      setErrorMsg(err.detail || "Failed to save playbook");
    }
  }

  async function toggleActive(pb: PlaybookItem) {
    setErrorMsg("");
    const action = pb.is_active ? "deactivate" : "activate";
    const res = await fetch(`/api/v1/playbooks/${pb.id}/${action}`, {
      method: "POST",
      headers: authHeaders,
    });
    if (res.ok) {
      await refresh();
    } else {
      const err = await res.json().catch(() => ({ detail: "Failed to update playbook status" }));
      setErrorMsg(err.detail || "Failed to update playbook status");
    }
  }

  return (
    <div className="space-y-6">
      {/* Disclaimer Banner */}
      <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-200 flex items-start gap-2.5">
        <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
        <div>
          <strong>Operational Templates Notice:</strong> Built-in playbooks are configurable operational examples only, not universally approved emergency procedures. Review and adapt every step, role, and escalation timer to local venue SOPs and emergency authority guidelines.
        </div>
      </div>

      {/* Analytics Overview */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
          <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
            <Activity className="w-3.5 h-3.5 text-sky-400" /> Executions
          </div>
          <div className="text-xl font-bold text-white mt-1">{analytics?.total_executions ?? 0}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
          <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" /> Completed
          </div>
          <div className="text-xl font-bold text-emerald-300 mt-1">{analytics?.completed_executions ?? 0}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
          <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
            <ShieldCheck className="w-3.5 h-3.5 text-teal-400" /> Avg Completion
          </div>
          <div className="text-xl font-bold text-teal-300 mt-1">{analytics?.avg_completion_pct ?? 0}%</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
          <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
            <AlertTriangle className="w-3.5 h-3.5 text-orange-400" /> Escalated
          </div>
          <div className="text-xl font-bold text-orange-300 mt-1">{analytics?.escalated_executions ?? 0}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
          <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
            <Clock className="w-3.5 h-3.5 text-amber-400" /> Avg Ack Time
          </div>
          <div className="text-xl font-bold text-amber-300 mt-1">
            {analytics?.avg_action_ack_sec != null ? `${Math.round(analytics.avg_action_ack_sec)}s` : "—"}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
          <div className="text-[11px] text-slate-400">Blocked / Skipped</div>
          <div className="text-xl font-bold text-rose-300 mt-1">
            {analytics?.blocked_actions ?? 0} / {analytics?.skipped_actions ?? 0}
          </div>
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-200 flex items-center justify-between">
          <span>{errorMsg}</span>
          <button onClick={() => setErrorMsg("")} className="underline">Dismiss</button>
        </div>
      )}

      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter playbooks by category"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
          >
            <option value="">All Categories</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>{c.replace("_", " ")}</option>
            ))}
          </select>
          {venues.length > 0 && (
            <select
              aria-label="Filter playbooks by venue"
              value={venueFilter}
              onChange={(e) => setVenueFilter(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
            >
              <option value="">All Venues & Defaults</option>
              {venues.map((v) => (
                <option key={v.id} value={v.id}>{v.name}</option>
              ))}
            </select>
          )}
        </div>
        <button
          onClick={openNewEditor}
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3.5 py-2 text-xs font-medium text-white"
        >
          <Plus className="w-3.5 h-3.5" /> Create Playbook
        </button>
      </div>

      {/* Playbook Editor Modal / Panel */}
      {showEditor && (
        <form onSubmit={savePlaybook} className="rounded-xl border border-emerald-500/40 bg-slate-900 p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <BookOpen className="w-4 h-4 text-emerald-400" />
              {editingId ? `Edit Playbook (Creates New Version)` : "Create Response Playbook"}
            </h3>
            <button type="button" onClick={() => setShowEditor(false)} className="text-xs text-slate-400 hover:text-white">
              Cancel
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            {!editingId && (
              <input
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="Code (e.g. PB-GATE-A)"
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
              />
            )}
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Playbook Name"
              className={`rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white ${editingId ? "md:col-span-2" : ""}`}
              required
            />
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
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
              <option value="all">All Severities</option>
              <option value="critical">Critical</option>
              <option value="warning">Warning</option>
              <option value="info">Info</option>
            </select>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <input
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Operational description & scope"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white md:col-span-2"
            />
            <div className="flex items-center gap-2 text-xs text-slate-300">
              <span>Escalate (m):</span>
              <input
                type="number"
                min={1}
                max={120}
                value={escalationMinutes}
                onChange={(e) => setEscalationMinutes(Number(e.target.value) || 5)}
                className="w-16 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-white"
              />
              <span>Remind (m):</span>
              <input
                type="number"
                min={1}
                max={60}
                value={reminderMinutes}
                onChange={(e) => setReminderMinutes(Number(e.target.value) || 3)}
                className="w-16 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-white"
              />
            </div>
            {!editingId && venues.length > 0 ? (
              <select
                value={venueId}
                onChange={(e) => setVenueId(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
              >
                <option value="">Platform Default (All Venues)</option>
                {venues.map((v) => (
                  <option key={v.id} value={v.id}>{v.name}</option>
                ))}
              </select>
            ) : (
              <input
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Version notes"
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
              />
            )}
          </div>

          <div className="space-y-2 border-t border-slate-800 pt-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-300">Ordered Response Steps</span>
              <button
                type="button"
                onClick={() =>
                  setSteps((prev) => [
                    ...prev,
                    {
                      title: "",
                      instruction: "",
                      responsible_role: "operator",
                      requires_approval: false,
                      estimated_minutes: 3,
                    },
                  ])
                }
                className="text-xs text-emerald-400 hover:underline"
              >
                + Add Step
              </button>
            </div>
            {steps.map((st, idx) => (
              <div key={idx} className="grid grid-cols-1 md:grid-cols-12 gap-2 items-center bg-slate-950/70 p-2.5 rounded-lg border border-slate-800">
                <span className="text-xs text-slate-400 font-semibold md:col-span-1">#{idx + 1}</span>
                <input
                  value={st.title}
                  onChange={(e) =>
                    setSteps((prev) => prev.map((item, i) => (i === idx ? { ...item, title: e.target.value } : item)))
                  }
                  placeholder="Step title"
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white md:col-span-3"
                  required
                />
                <input
                  value={st.instruction}
                  onChange={(e) =>
                    setSteps((prev) => prev.map((item, i) => (i === idx ? { ...item, instruction: e.target.value } : item)))
                  }
                  placeholder="Instruction"
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white md:col-span-4"
                />
                <select
                  value={st.responsible_role}
                  onChange={(e) =>
                    setSteps((prev) =>
                      prev.map((item, i) => (i === idx ? { ...item, responsible_role: e.target.value } : item))
                    )
                  }
                  className="rounded border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs text-white md:col-span-2"
                >
                  {ROLES.map((r) => (
                    <option key={r} value={r}>{r}</option>
                  ))}
                </select>
                <label className="flex items-center gap-1 text-[11px] text-slate-300 md:col-span-1">
                  <input
                    type="checkbox"
                    checked={st.requires_approval}
                    onChange={(e) =>
                      setSteps((prev) =>
                        prev.map((item, i) => (i === idx ? { ...item, requires_approval: e.target.checked } : item))
                      )
                    }
                  />
                  Appr
                </label>
                {steps.length > 1 && (
                  <button
                    type="button"
                    onClick={() => setSteps((prev) => prev.filter((_, i) => i !== idx))}
                    className="text-rose-400 hover:text-rose-300 md:col-span-1 flex justify-end"
                    title="Remove step"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            ))}
          </div>

          <div className="flex justify-end gap-2">
            <button type="submit" className="rounded-lg bg-emerald-600 hover:bg-emerald-500 px-4 py-2 text-xs font-medium text-white">
              {editingId ? "Publish New Version" : "Create Playbook"}
            </button>
          </div>
        </form>
      )}

      {/* Playbook Cards */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {playbooks.map((pb) => (
          <div key={pb.id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2 text-[11px]">
                  <span className="font-mono font-semibold text-emerald-300">{pb.code}</span>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 text-slate-300">v{pb.active_version}</span>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 text-sky-300 uppercase">{pb.incident_category}</span>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 text-amber-300 uppercase">{pb.severity}</span>
                  {pb.is_default_template && (
                    <span className="rounded border border-amber-500/30 bg-amber-500/10 px-1.5 py-0.5 text-amber-200">
                      Configurable Example
                    </span>
                  )}
                  <span className={`px-1.5 py-0.5 rounded text-[10px] ${pb.is_active ? "bg-emerald-500/20 text-emerald-300" : "bg-slate-800 text-slate-400"}`}>
                    {pb.is_active ? "ACTIVE" : "INACTIVE"}
                  </span>
                </div>
                <h4 className="text-sm font-semibold text-white">{pb.name}</h4>
                <p className="text-xs text-slate-400 line-clamp-2">{pb.description}</p>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <button
                  onClick={() => openEditPlaybook(pb)}
                  className="p-1.5 rounded-lg border border-slate-700 text-slate-300 hover:bg-slate-800"
                  title="Edit / New Version"
                >
                  <Edit3 className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={() => toggleActive(pb)}
                  className={`p-1.5 rounded-lg border ${pb.is_active ? "border-emerald-500/40 text-emerald-300 hover:bg-emerald-500/10" : "border-slate-700 text-slate-400 hover:bg-slate-800"}`}
                  title={pb.is_active ? "Deactivate" : "Activate"}
                >
                  <Power className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            <div className="space-y-1.5 border-t border-slate-800/80 pt-2.5">
              {pb.steps.map((st, idx) => (
                <div key={st.id || idx} className="flex items-center justify-between text-xs bg-slate-950/60 rounded px-2.5 py-1.5">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="text-slate-500 font-mono">#{st.step_order || idx + 1}</span>
                    <span className="text-slate-200 truncate">{st.title}</span>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0 text-[10px]">
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 text-sky-300 uppercase">{st.responsible_role}</span>
                    {st.requires_approval && (
                      <span className="rounded bg-amber-500/20 text-amber-300 px-1.5 py-0.5">Approval</span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
