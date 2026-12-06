import { useEffect, useState } from "react";
import {
  Users,
  Plus,
  Send,
  Trash2,
  Search,
  MapPin,
  CheckCircle2,
  Clock,
  Activity,
  ShieldCheck,
  RefreshCw,
} from "lucide-react";

interface ResponderItem {
  id: string;
  name: string;
  role: string;
  team: string;
  phone: string;
  email: string;
  telegram_chat_id: string;
  skills: string[];
  venue_id: string | null;
  assigned_zones: string[];
  availability_status: string;
  active_assignment_count: number;
  account_status: string;
  current_zone_id: string | null;
  location_confidence: string;
  location_updated_at: string | null;
}

interface RecommendationItem {
  responder: ResponderItem;
  suitability_score: number;
  reasons: string[];
}

interface DispatchAssignment {
  id: string;
  incident_id: string;
  incident_code: string;
  incident_title: string;
  incident_severity: string;
  responder_id: string;
  responder_name: string;
  responder_team: string;
  zone_id: string | null;
  responsibility: string;
  status: string;
  suitability_score: number | null;
  rejection_reason: string;
  version: number;
  dispatched_at: string | null;
  arrived_at: string | null;
  notifications?: Array<{ channel: string; delivery_status: string; retry_count: number }>;
}

interface DispatchAnalytics {
  total_responders: number;
  available_responders: number;
  busy_responders: number;
  off_duty_responders: number;
  active_dispatches: number;
  pending_acknowledgements: number;
  completion_rate_pct: number;
  avg_time_to_dispatch_sec: number | null;
  avg_time_to_ack_sec: number | null;
  team_availability: Record<string, { total: number; available: number; busy: number; off_duty: number }>;
}

interface IncidentOption {
  id: string;
  code: string;
  title: string;
  severity: string;
  zone_id?: string | null;
  status: string;
}

const TEAMS = [
  "security",
  "medical",
  "crowd_management",
  "technical_operations",
  "emergency_supervisors",
  "venue_administrators",
];

const SKILLS = [
  "first_aid",
  "cpr",
  "crowd_control",
  "egress_marshal",
  "de_escalation",
  "cctv_triage",
  "radio_ops",
  "incident_command",
];

export function RespondersPanel({ token, activeVenueId = "" }: { token: string; activeVenueId?: string }) {
  const [responders, setResponders] = useState<ResponderItem[]>([]);
  const [incidents, setIncidents] = useState<IncidentOption[]>([]);
  const [dispatches, setDispatches] = useState<DispatchAssignment[]>([]);
  const [analytics, setAnalytics] = useState<DispatchAnalytics | null>(null);
  const [recommendations, setRecommendations] = useState<RecommendationItem[]>([]);

  // Filters
  const [search, setSearch] = useState("");
  const [teamFilter, setTeamFilter] = useState("");
  const [skillFilter, setSkillFilter] = useState("");
  const [availFilter, setAvailFilter] = useState("");

  // New responder form
  const [name, setName] = useState("");
  const [accountUsername, setAccountUsername] = useState("");
  const [role, setRole] = useState("responder");
  const [team, setTeam] = useState("security");
  const [selectedSkills, setSelectedSkills] = useState<string[]>(["crowd_control"]);
  const [zoneInput, setZoneInput] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [tg, setTg] = useState("");

  // Dispatch & recommendation state
  const [selectedInc, setSelectedInc] = useState("");
  const [responsibility, setResponsibility] = useState("Primary Crowd & Safety Response");
  const [reqSkill, setReqSkill] = useState("");
  const [legacyLinks, setLegacyLinks] = useState<Array<{ responder_name: string; respond_url: string }>>([]);
  const [zoneCheckinInputs, setZoneCheckinInputs] = useState<Record<string, string>>({});
  const [rejectTarget, setRejectTarget] = useState<DispatchAssignment | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState("");

  const authHeaders = { Authorization: `Bearer ${token}` };

  async function refresh() {
    const params = new URLSearchParams();
    if (search.trim()) params.set("q", search.trim());
    if (teamFilter) params.set("team", teamFilter);
    if (skillFilter) params.set("skill", skillFilter);
    if (availFilter) params.set("availability_status", availFilter);
    if (activeVenueId) params.set("venue_id", activeVenueId);
    const qs = params.toString() ? `?${params.toString()}` : "";
    const vq = activeVenueId ? `?venue_id=${encodeURIComponent(activeVenueId)}` : "";

    const [rRes, iRes, dRes, aRes] = await Promise.all([
      fetch(`/api/v1/responders${qs}`, { headers: authHeaders }),
      fetch(`/api/v1/incidents${vq}`, { headers: authHeaders }),
      fetch(`/api/v1/dispatches${vq}`, { headers: authHeaders }),
      fetch(`/api/v1/dispatches/analytics${vq}`, { headers: authHeaders }),
    ]);
    if (rRes.ok) setResponders((await rRes.json()).items || []);
    if (iRes.ok) {
      const iList = (await iRes.json()).items || [];
      setIncidents(iList);
      if (!selectedInc && iList.length) setSelectedInc(iList[0].id);
    }
    if (dRes.ok) setDispatches((await dRes.json()).items || []);
    if (aRes.ok) setAnalytics(await aRes.json());
  }

  useEffect(() => {
    refresh();
  }, [token, activeVenueId, search, teamFilter, skillFilter, availFilter]);

  async function addResponder(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg("");
    const res = await fetch("/api/v1/responders", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({
        name,
        account_username: accountUsername.trim(),
        role,
        team,
        venue_id: activeVenueId || null,
        skills: selectedSkills,
        assigned_zones: zoneInput.trim() ? [zoneInput.trim()] : [],
        phone,
        email,
        telegram_chat_id: tg,
      }),
    });
    if (res.ok) {
      setName("");
      setAccountUsername("");
      setZoneInput("");
      setPhone("");
      setEmail("");
      setTg("");
      await refresh();
    } else {
      const err = await res.json().catch(() => ({ detail: "Failed to add responder" }));
      setErrorMsg(err.detail || "Failed to add responder");
    }
  }

  async function updateAvailability(id: string, availability_status: string) {
    setErrorMsg("");
    await fetch(`/api/v1/responders/${id}/availability`, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ availability_status }),
    });
    await refresh();
  }

  async function checkInZone(id: string) {
    const z = (zoneCheckinInputs[id] || "").trim();
    if (!z) return;
    await fetch(`/api/v1/responders/${id}/zone`, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ zone_id: z, source: "manual_checkin", confidence: "high" }),
    });
    setZoneCheckinInputs((p) => ({ ...p, [id]: "" }));
    await refresh();
  }

  async function deleteResponder(id: string) {
    await fetch(`/api/v1/responders/${id}`, { method: "DELETE", headers: authHeaders });
    await refresh();
  }

  async function fetchRecommendations() {
    if (!selectedInc) return;
    setErrorMsg("");
    const res = await fetch(`/api/v1/incidents/${selectedInc}/responder-recommendations`, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({
        required_skills: reqSkill ? [reqSkill] : [],
      }),
    });
    if (res.ok) {
      setRecommendations((await res.json()).recommendations || []);
    }
  }

  async function authorizeAndDispatch(rec: RecommendationItem) {
    if (!selectedInc) return;
    setErrorMsg("");
    const res = await fetch("/api/v1/dispatches", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({
        incident_id: selectedInc,
        responder_id: rec.responder.id,
        responsibility,
        required_skills: reqSkill ? [reqSkill] : [],
        initial_status: "dispatched",
        suitability_score: rec.suitability_score,
        recommendation_reasons: rec.reasons,
      }),
    });
    if (res.ok) {
      // Also issue legacy one-time responder link if needed
      const linkRes = await fetch(`/api/v1/incidents/${selectedInc}/dispatch`, {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({ responder_id: rec.responder.id }),
      });
      if (linkRes.ok) {
        const lData = await linkRes.json();
        setLegacyLinks(lData.dispatches || []);
      }
      await refresh();
      await fetchRecommendations();
    } else {
      const err = await res.json().catch(() => ({ detail: "Dispatch failed" }));
      setErrorMsg(err.detail || "Dispatch failed");
    }
  }

  async function transitionDispatch(a: DispatchAssignment, to_status: string, explicitReason = "") {
    setErrorMsg("");
    if (to_status === "rejected" && !explicitReason.trim()) {
      setRejectTarget(a);
      setRejectReason("");
      return;
    }
    const res = await fetch(`/api/v1/dispatches/${a.id}/transition`, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ to_status, reason: explicitReason.trim(), expected_version: a.version }),
    });
    if (res.ok) {
      setRejectTarget(null);
      setRejectReason("");
      await refresh();
    } else {
      const err = await res.json().catch(() => ({ detail: "Transition failed" }));
      setErrorMsg(err.detail || "Transition failed");
    }
  }

  const zonesMap: Record<string, ResponderItem[]> = {};
  for (const r of responders) {
    const z = r.current_zone_id || (r.assigned_zones && r.assigned_zones[0]) || "Unassigned";
    zonesMap[z] = zonesMap[z] || [];
    zonesMap[z].push(r);
  }

  return (
    <div className="space-y-6">
      {/* Analytics KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
          <div className="text-[11px] text-slate-400">Total Responders</div>
          <div className="text-xl font-bold text-white mt-1">{analytics?.total_responders ?? responders.length}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
          <div className="text-[11px] text-slate-400">Available</div>
          <div className="text-xl font-bold text-emerald-300 mt-1">{analytics?.available_responders ?? 0}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
          <div className="text-[11px] text-slate-400">Assigned / Busy</div>
          <div className="text-xl font-bold text-amber-300 mt-1">{analytics?.busy_responders ?? 0}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
          <div className="text-[11px] text-slate-400">Off Duty</div>
          <div className="text-xl font-bold text-slate-400 mt-1">{analytics?.off_duty_responders ?? 0}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
          <div className="text-[11px] text-slate-400">Active Dispatches</div>
          <div className="text-xl font-bold text-sky-300 mt-1">{analytics?.active_dispatches ?? 0}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
          <div className="text-[11px] text-slate-400">Pending Ack</div>
          <div className="text-xl font-bold text-orange-300 mt-1">{analytics?.pending_acknowledgements ?? 0}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
          <div className="text-[11px] text-slate-400">Completion Rate</div>
          <div className="text-xl font-bold text-teal-300 mt-1">{analytics?.completion_rate_pct ?? 0}%</div>
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-200 flex items-center justify-between">
          <span>{errorMsg}</span>
          <button onClick={() => setErrorMsg("")} className="underline">Dismiss</button>
        </div>
      )}

      {/* Add Responder Form */}
      <form onSubmit={addResponder} className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <Users className="w-4 h-4 text-sky-400" /> Register Responder Profile
        </h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-2">
          <input aria-label="Responder Name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Responder Name" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" required />
          <input aria-label="Account Username" value={accountUsername} onChange={(e) => setAccountUsername(e.target.value)} placeholder="Account Username (PWA login)" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          <select aria-label="Responder Team" value={team} onChange={(e) => setTeam(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white">
            {TEAMS.map((t) => <option key={t} value={t}>{t.replace("_", " ")}</option>)}
          </select>
          <input aria-label="Responder Role" value={role} onChange={(e) => setRole(e.target.value)} placeholder="Role (e.g. medic, marshal)" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          <input aria-label="Assigned Zone ID" value={zoneInput} onChange={(e) => setZoneInput(e.target.value)} placeholder="Zone ID (optional)" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          <input aria-label="Responder Email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Email" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          <input aria-label="Responder Phone" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Phone (optional)" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          <input aria-label="Telegram Chat ID" value={tg} onChange={(e) => setTg(e.target.value)} placeholder="Telegram Chat ID (optional)" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          <button type="submit" className="inline-flex items-center justify-center gap-1 rounded-lg bg-sky-600 hover:bg-sky-500 px-3 py-2 text-xs font-medium text-white">
            <Plus className="w-3.5 h-3.5" /> Add Responder
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-300">
          <span className="text-slate-400">Skills:</span>
          {SKILLS.map((sk) => (
            <label key={sk} className="inline-flex items-center gap-1 bg-slate-950 border border-slate-800 rounded px-2 py-1 cursor-pointer">
              <input
                type="checkbox"
                checked={selectedSkills.includes(sk)}
                onChange={(e) =>
                  setSelectedSkills((prev) => (e.target.checked ? [...prev, sk] : prev.filter((x) => x !== sk)))
                }
              />
              {sk.replace("_", " ")}
            </label>
          ))}
        </div>
      </form>

      {/* Intelligent Dispatch & Recommendation Panel */}
      <div className="rounded-xl border border-emerald-500/30 bg-slate-900/60 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-emerald-400" /> Intelligent Dispatch Recommendations (Supervisor Authorized)
          </h3>
          <button onClick={fetchRecommendations} className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-xs font-medium text-white">
            <RefreshCw className="w-3.5 h-3.5" /> Recommend Responders
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
          <select value={selectedInc} onChange={(e) => setSelectedInc(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white">
            {incidents.map((i) => <option key={i.id} value={i.id}>{i.code} — {i.title}</option>)}
          </select>
          <input value={responsibility} onChange={(e) => setResponsibility(e.target.value)} placeholder="Assigned responsibility" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          <select value={reqSkill} onChange={(e) => setReqSkill(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white">
            <option value="">Any Required Skill</option>
            {SKILLS.map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
          </select>
        </div>

        {recommendations.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {recommendations.map((rec) => (
              <div key={rec.responder.id} className="rounded-lg border border-slate-800 bg-slate-950/80 p-3 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <div>
                    <span className="font-semibold text-white">{rec.responder.name}</span>{" "}
                    <span className="text-sky-300 uppercase">[{rec.responder.team}]</span>
                  </div>
                  <span className="rounded bg-emerald-500/20 border border-emerald-500/40 px-2 py-0.5 text-emerald-300 font-bold">
                    Score {rec.suitability_score}%
                  </span>
                </div>
                <ul className="list-disc list-inside text-[11px] text-slate-400 space-y-0.5">
                  {rec.reasons.map((rs, i) => <li key={i}>{rs}</li>)}
                </ul>
                <button
                  onClick={() => authorizeAndDispatch(rec)}
                  className="inline-flex items-center gap-1 rounded bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-xs text-white"
                >
                  <Send className="w-3 h-3" /> Authorize & Dispatch
                </button>
              </div>
            ))}
          </div>
        )}

        {legacyLinks.map((d, idx) => (
          <div key={idx} className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200 flex items-center justify-between gap-2">
            <span>One-time response link for <strong>{d.responder_name}</strong>:</span>
            <a href={d.respond_url} target="_blank" rel="noreferrer" className="underline text-sky-300 truncate">{d.respond_url}</a>
          </div>
        ))}
      </div>

      {/* Active Dispatches Table */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <Activity className="w-4 h-4 text-amber-400" /> Dispatch Assignments ({dispatches.length})
        </h3>
        {rejectTarget && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-950/30 p-3 flex flex-wrap items-center gap-2 text-xs">
            <span className="text-rose-200">Rejection reason for {rejectTarget.responder_name}:</span>
            <input
              aria-label="Dispatch rejection reason"
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              placeholder="Enter required reason..."
              className="flex-1 min-w-[180px] rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-white"
            />
            <button
              type="button"
              onClick={() => transitionDispatch(rejectTarget, "rejected", rejectReason)}
              disabled={!rejectReason.trim()}
              className="rounded bg-rose-600 hover:bg-rose-500 disabled:opacity-50 px-2.5 py-1 text-white"
            >
              Confirm Reject
            </button>
            <button
              type="button"
              onClick={() => { setRejectTarget(null); setRejectReason(""); }}
              className="rounded border border-slate-700 px-2.5 py-1 text-slate-300"
            >
              Cancel
            </button>
          </div>
        )}
        <div className="space-y-2">
          {dispatches.map((a) => (
            <div key={a.id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="space-y-0.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-white">{a.responder_name}</span>
                  <span className="text-sky-300 uppercase">[{a.responder_team}]</span>
                  <span className="text-slate-400">→ {a.incident_code}: {a.responsibility}</span>
                  <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-amber-300 uppercase text-[10px]">{a.status.replace("_", " ")}</span>
                </div>
                {a.rejection_reason && <div className="text-[11px] text-rose-300">Rejected: {a.rejection_reason}</div>}
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {a.status === "dispatched" && (
                  <button onClick={() => transitionDispatch(a, "acknowledged")} className="rounded bg-sky-600/20 border border-sky-500/40 px-2 py-1 text-[11px] text-sky-300">Acknowledge</button>
                )}
                {(a.status === "dispatched" || a.status === "acknowledged") && (
                  <>
                    <button onClick={() => transitionDispatch(a, "accepted")} className="rounded bg-emerald-600/20 border border-emerald-500/40 px-2 py-1 text-[11px] text-emerald-300">Accept</button>
                    <button onClick={() => transitionDispatch(a, "rejected")} className="rounded bg-rose-600/20 border border-rose-500/40 px-2 py-1 text-[11px] text-rose-300">Reject</button>
                  </>
                )}
                {a.status === "accepted" && (
                  <button onClick={() => transitionDispatch(a, "on_scene")} className="rounded bg-teal-600/20 border border-teal-500/40 px-2 py-1 text-[11px] text-teal-300">On Scene</button>
                )}
                {(a.status === "on_scene" || a.status === "assisting" || a.status === "accepted") && (
                  <button onClick={() => transitionDispatch(a, "completed")} className="rounded bg-emerald-600 px-2 py-1 text-[11px] text-white">Complete</button>
                )}
              </div>
            </div>
          ))}
          {dispatches.length === 0 && <p className="text-xs text-slate-400">No dispatches recorded yet.</p>}
        </div>
      </div>

      {/* Directory & Zone Map */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-white">Responder Directory ({responders.length})</h3>
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
                <input aria-label="Search responders" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search..." className="pl-7 pr-2 py-1 rounded border border-slate-700 bg-slate-950 text-xs text-white w-32" />
              </div>
              <select aria-label="Filter by team" value={teamFilter} onChange={(e) => setTeamFilter(e.target.value)} className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white">
                <option value="">All Teams</option>
                {TEAMS.map((t) => <option key={t} value={t}>{t.replace("_", " ")}</option>)}
              </select>
              <select aria-label="Filter by skill" value={skillFilter} onChange={(e) => setSkillFilter(e.target.value)} className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white">
                <option value="">All Skills</option>
                {SKILLS.map((sk) => <option key={sk} value={sk}>{sk.replace("_", " ")}</option>)}
              </select>
              <select aria-label="Filter by availability" value={availFilter} onChange={(e) => setAvailFilter(e.target.value)} className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white">
                <option value="">All Status</option>
                <option value="available">Available</option>
                <option value="assigned">Assigned</option>
                <option value="busy">Busy</option>
                <option value="unavailable">Unavailable</option>
                <option value="off_duty">Off Duty</option>
              </select>
            </div>
          </div>

          <div className="space-y-2">
            {responders.map((r) => (
              <div key={r.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-white">{r.name}</span>
                    <span className="uppercase text-sky-300">[{r.team}]</span>
                    <span className="text-slate-400">Workload: {r.active_assignment_count}</span>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {(r.skills || []).map((s) => (
                      <span key={s} className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">{s}</span>
                    ))}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    aria-label={`Availability for ${r.name}`}
                    value={r.availability_status}
                    onChange={(e) => updateAvailability(r.id, e.target.value)}
                    className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-white"
                  >
                    <option value="available">Available</option>
                    <option value="busy">Busy</option>
                    <option value="unavailable">Unavailable</option>
                    <option value="off_duty">Off Duty</option>
                  </select>
                  <input
                    aria-label={`Zone check-in for ${r.name}`}
                    value={zoneCheckinInputs[r.id] || ""}
                    onChange={(e) => setZoneCheckinInputs((p) => ({ ...p, [r.id]: e.target.value }))}
                    placeholder="Zone check-in..."
                    className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-white w-28"
                  />
                  <button onClick={() => checkInZone(r.id)} className="rounded bg-slate-800 hover:bg-slate-700 px-2 py-1 text-[11px] text-slate-200">Set Zone</button>
                  {confirmDeleteId === r.id ? (
                    <span className="inline-flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => { setConfirmDeleteId(null); deleteResponder(r.id); }}
                        className="rounded bg-rose-600 hover:bg-rose-500 px-2 py-0.5 text-[10px] text-white"
                      >
                        Confirm
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(null)}
                        className="rounded border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-300"
                      >
                        Cancel
                      </button>
                    </span>
                  ) : (
                    <button
                      type="button"
                      aria-label={`Delete responder ${r.name}`}
                      title={`Delete ${r.name}`}
                      onClick={() => setConfirmDeleteId(r.id)}
                      className="text-rose-400 hover:text-rose-300"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Operational Zone Map (Non-Covert) */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <MapPin className="w-4 h-4 text-emerald-400" /> Operational Zone Assignments
          </h3>
          <p className="text-[11px] text-slate-400">
            Manual check-ins & supervisor zone assignments only (no covert GPS tracking).
          </p>
          <div className="space-y-2">
            {Object.entries(zonesMap).map(([zone, list]) => (
              <div key={zone} className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 text-xs space-y-1">
                <div className="font-semibold text-emerald-300">{zone} ({list.length})</div>
                {list.map((r) => (
                  <div key={r.id} className="text-[11px] text-slate-300 flex justify-between">
                    <span>{r.name} ({r.team})</span>
                    <span className="text-slate-500">{r.location_confidence}</span>
                  </div>
                ))}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
