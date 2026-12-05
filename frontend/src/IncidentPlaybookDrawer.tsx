import { useEffect, useState } from "react";
import {
  BookOpen,
  Play,
  CheckCircle2,
  XCircle,
  SkipForward,
  ShieldCheck,
  ArrowUpRight,
} from "lucide-react";

interface PlaybookSummary {
  id: string;
  code: string;
  name: string;
  description: string;
  incident_category: string;
  severity: string;
  active_version: number;
  steps: Array<{
    id: string;
    step_order: number;
    title: string;
    responsible_role: string;
    requires_approval: boolean;
  }>;
}

interface ActionExecution {
  id: string;
  step_order: number;
  title: string;
  instruction: string;
  responsible_role: string;
  requires_approval: boolean;
  status: string;
  assigned_user: string;
  reason: string;
  acknowledged_by: string;
  approval_status: string;
}

interface PlaybookExecution {
  id: string;
  playbook_code: string;
  playbook_name: string;
  status: string;
  escalation_level: number;
  version: number;
  progress_pct: number;
  initiated_by: string;
  actions: ActionExecution[];
  audit_events: Array<{
    id: string;
    event_type: string;
    actor_label: string;
    detail: string;
    created_at: string;
  }>;
}

export function IncidentPlaybookDrawer({ token, incidentId }: { token: string; incidentId: string }) {
  const [recommended, setRecommended] = useState<PlaybookSummary | null>(null);
  const [executions, setExecutions] = useState<PlaybookExecution[]>([]);
  const [reasonInputs, setReasonInputs] = useState<Record<string, string>>({});
  const [errorMsg, setErrorMsg] = useState("");

  const authHeaders = { Authorization: `Bearer ${token}` };

  async function loadPlaybookState() {
    const res = await fetch(`/api/v1/incidents/${incidentId}/recommended-playbook`, { headers: authHeaders });
    if (res.ok) {
      const data = await res.json();
      setRecommended(data.recommended || null);
      setExecutions(data.executions || []);
    }
  }

  useEffect(() => {
    setErrorMsg("");
    loadPlaybookState();
  }, [incidentId, token]);

  async function initiatePlaybook(playbookId?: string) {
    setErrorMsg("");
    const res = await fetch(`/api/v1/incidents/${incidentId}/playbook-executions`, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ playbook_id: playbookId || null }),
    });
    if (res.ok) {
      await loadPlaybookState();
    } else {
      const err = await res.json().catch(() => ({ detail: "Could not start playbook" }));
      setErrorMsg(err.detail || "Could not start playbook");
    }
  }

  async function updateAction(exe: PlaybookExecution, actionId: string, status: string) {
    setErrorMsg("");
    const reason = (reasonInputs[actionId] || "").trim();
    const res = await fetch(`/api/v1/playbook-executions/${exe.id}/actions/${actionId}`, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ status, reason, expected_version: exe.version }),
    });
    if (res.ok) {
      await loadPlaybookState();
    } else {
      const err = await res.json().catch(() => ({ detail: "Action update failed" }));
      setErrorMsg(err.detail || "Action update failed");
    }
  }

  async function approveAction(exe: PlaybookExecution, actionId: string, decision: "approved" | "rejected") {
    setErrorMsg("");
    const res = await fetch(`/api/v1/playbook-executions/${exe.id}/actions/${actionId}/approve`, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ decision, comment: `${decision} from Command Center`, expected_version: exe.version }),
    });
    if (res.ok) {
      await loadPlaybookState();
    } else {
      const err = await res.json().catch(() => ({ detail: "Approval failed" }));
      setErrorMsg(err.detail || "Approval failed");
    }
  }

  async function escalateExecution(exe: PlaybookExecution) {
    setErrorMsg("");
    const res = await fetch(`/api/v1/playbook-executions/${exe.id}/escalate`, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ reason: "Escalated from incident drawer", expected_version: exe.version }),
    });
    if (res.ok) {
      await loadPlaybookState();
    } else {
      const err = await res.json().catch(() => ({ detail: "Escalation failed" }));
      setErrorMsg(err.detail || "Escalation failed");
    }
  }

  const activeExec = executions.find((e) => e.status === "active" || e.status === "escalated") || executions[0] || null;

  return (
    <div className="border-t border-slate-800 pt-4 space-y-3">
      <div className="flex items-center justify-between">
        <div className="text-xs font-semibold text-slate-200 flex items-center gap-2">
          <BookOpen className="w-4 h-4 text-emerald-400" />
          Emergency Response Playbook Engine
        </div>
        {activeExec && (
          <div className="flex items-center gap-2 text-[11px]">
            <span className="text-emerald-300 font-semibold">{activeExec.progress_pct}% Complete</span>
            {activeExec.escalation_level > 0 && (
              <span className="rounded bg-orange-500/20 border border-orange-500/40 px-2 py-0.5 text-orange-300">
                Escalation L{activeExec.escalation_level}
              </span>
            )}
            {activeExec.status !== "completed" && (
              <button
                onClick={() => escalateExecution(activeExec)}
                className="inline-flex items-center gap-1 rounded bg-orange-600/20 border border-orange-500/40 px-2 py-0.5 text-orange-300 hover:bg-orange-600/30"
              >
                <ArrowUpRight className="w-3 h-3" /> Escalate Playbook
              </button>
            )}
          </div>
        )}
      </div>

      {errorMsg && (
        <div className="rounded border border-rose-500/40 bg-rose-500/10 px-3 py-1.5 text-xs text-rose-200">
          {errorMsg}
        </div>
      )}

      {!activeExec && recommended && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <div className="text-xs font-semibold text-emerald-200">
              Recommended Playbook: {recommended.code} — {recommended.name}
            </div>
            <div className="text-[11px] text-slate-300">
              {recommended.steps.length} steps · Category: {recommended.incident_category} · v{recommended.active_version}
            </div>
          </div>
          <button
            onClick={() => initiatePlaybook(recommended.id)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-xs font-medium text-white"
          >
            <Play className="w-3.5 h-3.5" /> Initiate Playbook
          </button>
        </div>
      )}

      {activeExec && (
        <div className="space-y-3">
          <div className="w-full h-1.5 rounded-full bg-slate-800 overflow-hidden">
            <div className="h-full bg-emerald-500 transition-all" style={{ width: `${activeExec.progress_pct}%` }} />
          </div>

          <div className="space-y-2">
            {activeExec.actions.map((act) => (
              <div key={act.id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 space-y-2 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-slate-500">#{act.step_order}</span>
                    <span className="font-semibold text-white">{act.title}</span>
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-sky-300 uppercase">
                      {act.responsible_role}
                    </span>
                    {act.requires_approval && (
                      <span className={`rounded px-1.5 py-0.5 text-[10px] ${
                        act.approval_status === "approved"
                          ? "bg-emerald-500/20 text-emerald-300"
                          : act.approval_status === "rejected"
                          ? "bg-rose-500/20 text-rose-300"
                          : "bg-amber-500/20 text-amber-300"
                      }`}>
                        Approval: {act.approval_status}
                      </span>
                    )}
                  </div>
                  <span className="uppercase font-semibold text-[11px] text-amber-300">{act.status.replace("_", " ")}</span>
                </div>

                {act.instruction && <p className="text-[11px] text-slate-400">{act.instruction}</p>}
                {act.reason && <p className="text-[11px] text-rose-300">Reason: {act.reason}</p>}

                {act.status !== "completed" && act.status !== "skipped" && (
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    {act.status === "pending" && (
                      <button
                        onClick={() => updateAction(activeExec, act.id, "in_progress")}
                        className="rounded bg-sky-600 hover:bg-sky-500 px-2.5 py-1 text-[11px] text-white"
                      >
                        Start Step
                      </button>
                    )}
                    {act.status === "in_progress" && (
                      <button
                        onClick={() => updateAction(activeExec, act.id, "completed")}
                        className="inline-flex items-center gap-1 rounded bg-emerald-600 hover:bg-emerald-500 px-2.5 py-1 text-[11px] text-white"
                      >
                        <CheckCircle2 className="w-3 h-3" /> Complete
                      </button>
                    )}
                    {act.requires_approval && act.approval_status === "pending" && (
                      <>
                        <button
                          onClick={() => approveAction(activeExec, act.id, "approved")}
                          className="inline-flex items-center gap-1 rounded bg-teal-600 hover:bg-teal-500 px-2.5 py-1 text-[11px] text-white"
                        >
                          <ShieldCheck className="w-3 h-3" /> Approve
                        </button>
                        <button
                          onClick={() => approveAction(activeExec, act.id, "rejected")}
                          className="inline-flex items-center gap-1 rounded bg-rose-600/20 border border-rose-500/40 px-2.5 py-1 text-[11px] text-rose-300"
                        >
                          Reject
                        </button>
                      </>
                    )}
                    <input
                      value={reasonInputs[act.id] || ""}
                      onChange={(e) => setReasonInputs((p) => ({ ...p, [act.id]: e.target.value }))}
                      placeholder="Reason to block/skip..."
                      className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-white"
                    />
                    <button
                      onClick={() => updateAction(activeExec, act.id, "blocked")}
                      className="inline-flex items-center gap-1 rounded border border-rose-500/40 px-2 py-1 text-[11px] text-rose-300 hover:bg-rose-500/10"
                    >
                      <XCircle className="w-3 h-3" /> Block
                    </button>
                    <button
                      onClick={() => updateAction(activeExec, act.id, "skipped")}
                      className="inline-flex items-center gap-1 rounded border border-slate-700 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
                    >
                      <SkipForward className="w-3 h-3" /> Skip
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>

          {activeExec.audit_events.length > 0 && (
            <div className="space-y-1">
              <div className="text-[11px] font-semibold text-slate-400">Playbook Action History</div>
              {activeExec.audit_events.slice(-6).map((ev) => (
                <div key={ev.id} className="text-[11px] text-slate-400 flex justify-between bg-slate-950/40 px-2.5 py-1 rounded">
                  <span><strong className="text-slate-200">{ev.actor_label}</strong>: {ev.detail}</span>
                  <span>{ev.created_at ? new Date(ev.created_at).toLocaleTimeString() : ""}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
