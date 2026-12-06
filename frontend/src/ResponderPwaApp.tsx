import { useEffect, useState } from "react";
import {
  ShieldAlert,
  Home,
  ClipboardList,
  User,
  Wifi,
  WifiOff,
  Download,
  Bell,
  LogOut,
  CheckCircle2,
  XCircle,
  Navigation,
  MapPin,
  Send,
  RefreshCw,
  Lock,
  ChevronLeft,
} from "lucide-react";

interface PwaAssignment {
  id: string;
  incident_id: string;
  incident_code: string;
  incident_title: string;
  incident_category: string;
  incident_severity: string;
  incident_summary: string;
  venue_id: string | null;
  zone_id: string | null;
  responsibility: string;
  status: string;
  rejection_reason: string;
  authorized_by: string;
  version: number;
  created_at: string | null;
  playbook_execution?: {
    id: string;
    status: string;
    version: number;
    actions: Array<{
      id: string;
      step_order: number;
      title: string;
      instruction: string;
      responsible_role: string;
      requires_approval: boolean;
      approval_status: string;
      status: string;
      reason: string;
    }>;
  } | null;
  communications?: Array<{ id: string; comm_type: string; message: string; created_at: string | null }>;
  events?: Array<{ id: string; from_status: string; to_status: string; actor_label: string; reason: string; created_at: string | null }>;
}

interface PwaHomeData {
  responder: {
    id: string;
    name: string;
    role: string;
    team: string;
    skills: string[];
    venue_id: string | null;
    assigned_zones: string[];
    availability_status: string;
  };
  active_assignment_count: number;
  pending_acknowledgement_count: number;
  priority_assignments: PwaAssignment[];
  notifications: Array<{ id: string; assignment_id: string; delivery_status: string; preview: string; created_at: string | null }>;
  push: { vapid_configured: boolean; vapid_public_key: string; active_subscriptions: number };
}

interface QueuedOp {
  client_op_id: string;
  kind: "assignment_action" | "communication" | "availability";
  assignment_id?: string;
  payload: Record<string, unknown>;
  queued_at: string;
}

const QUEUE_KEY = "cg_pwa_offline_queue_v1";

function loadQueue(): QueuedOp[] {
  try {
    return JSON.parse(localStorage.getItem(QUEUE_KEY) || "[]");
  } catch {
    return [];
  }
}

function saveQueue(items: QueuedOp[]) {
  localStorage.setItem(QUEUE_KEY, JSON.stringify(items));
}

export function ResponderPwaApp() {
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem("cs_pwa_token"));
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [authError, setAuthError] = useState("");

  const [tab, setTab] = useState<"home" | "assignments" | "profile">("home");
  const [homeData, setHomeData] = useState<PwaHomeData | null>(null);
  const [assignments, setAssignments] = useState<PwaAssignment[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [selected, setSelected] = useState<PwaAssignment | null>(null);

  const [online, setOnline] = useState<boolean>(navigator.onLine);
  const [queue, setQueue] = useState<QueuedOp[]>(() => loadQueue());
  const [syncMsg, setSyncMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [installPrompt, setInstallPrompt] = useState<any>(null);
  const [pushStatusMsg, setPushStatusMsg] = useState("");

  // Forms inside detail view
  const [rejectReason, setRejectReason] = useState("");
  const [showRejectBox, setShowRejectBox] = useState(false);
  const [commType, setCommType] = useState("operational_note");
  const [commMsg, setCommMsg] = useState("");
  const [stepReason, setStepReason] = useState<Record<string, string>>({});

  useEffect(() => {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    }
    const onOnline = () => setOnline(true);
    const onOffline = () => setOnline(false);
    const onInstall = (e: Event) => {
      e.preventDefault();
      setInstallPrompt(e);
    };
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    window.addEventListener("beforeinstallprompt", onInstall);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
      window.removeEventListener("beforeinstallprompt", onInstall);
    };
  }, []);

  const authHeaders: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};

  async function refreshAll() {
    if (!token || !navigator.onLine) return;
    const [hRes, aRes] = await Promise.all([
      fetch("/api/v1/pwa/me", { headers: authHeaders }),
      fetch(`/api/v1/pwa/assignments${statusFilter ? `?status_filter=${encodeURIComponent(statusFilter)}` : ""}`, {
        headers: authHeaders,
      }),
    ]);
    if (hRes.status === 401) {
      handleLogout();
      return;
    }
    if (hRes.ok) {
      setHomeData(await hRes.json());
    } else {
      const err = await hRes.json().catch(() => ({ detail: "Responder access denied" }));
      setErrorMsg(err.detail || "Responder access denied");
    }
    if (aRes.ok) {
      setAssignments((await aRes.json()).items || []);
    }
  }

  async function loadAssignmentDetail(id: string) {
    if (!token || !navigator.onLine) return;
    setErrorMsg("");
    const res = await fetch(`/api/v1/pwa/assignments/${id}`, { headers: authHeaders });
    if (res.ok) {
      setSelected(await res.json());
    } else {
      const err = await res.json().catch(() => ({ detail: "Failed to load assignment" }));
      setErrorMsg(err.detail || "Failed to load assignment");
    }
  }

  useEffect(() => {
    if (token) refreshAll();
  }, [token, statusFilter, online]);

  async function syncQueue() {
    if (!token || !navigator.onLine || queue.length === 0) return;
    setSyncMsg("Synchronizing queued updates...");
    const res = await fetch("/api/v1/pwa/sync", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ items: queue }),
    });
    if (res.ok) {
      const data = await res.json();
      const results: Array<{ client_op_id: string; status: string; detail?: string }> = data.results || [];
      const failedIds = new Set(results.filter((r) => r.status !== "applied").map((r) => r.client_op_id));
      const appliedCount = results.filter((r) => r.status === "applied").length;
      const conflictCount = results.filter((r) => r.status === "conflict").length;
      const remaining = queue.filter((q) => failedIds.has(q.client_op_id));
      saveQueue(remaining);
      setQueue(remaining);
      setSyncMsg(
        `Synced ${appliedCount} update(s)` + (conflictCount ? ` · ${conflictCount} conflict(s) need review` : "")
      );
      await refreshAll();
      if (selected) await loadAssignmentDetail(selected.id);
    }
  }

  useEffect(() => {
    if (online && token && queue.length > 0) {
      syncQueue();
    }
  }, [online, token]);

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setAuthError("");
    const res = await fetch("/api/v1/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: username.trim(), password }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      setAuthError(data.detail || "Invalid credentials");
      return;
    }
    sessionStorage.setItem("cs_pwa_token", data.access_token);
    setToken(data.access_token);
    setPassword("");
  }

  function handleLogout() {
    if (token) {
      fetch("/api/v1/auth/logout", { method: "POST", headers: authHeaders }).catch(() => {});
    }
    sessionStorage.removeItem("cs_pwa_token");
    localStorage.removeItem(QUEUE_KEY);
    setQueue([]);
    setToken(null);
    setHomeData(null);
    setSelected(null);
  }

  function enqueueOffline(op: Omit<QueuedOp, "client_op_id" | "queued_at">) {
    const next: QueuedOp = {
      ...op,
      client_op_id: `op_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
      queued_at: new Date().toISOString(),
    };
    const updated = [...queue, next];
    saveQueue(updated);
    setQueue(updated);
    setSyncMsg("Saved locally to offline queue — pending server confirmation.");
  }

  async function performAction(a: PwaAssignment, action: string, reason = "") {
    setErrorMsg("");
    if (!navigator.onLine) {
      enqueueOffline({
        kind: "assignment_action",
        assignment_id: a.id,
        payload: { action, reason, expected_version: a.version },
      });
      return;
    }
    const res = await fetch(`/api/v1/pwa/assignments/${a.id}/action`, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ action, reason, expected_version: a.version }),
    });
    if (res.ok) {
      setShowRejectBox(false);
      setRejectReason("");
      await loadAssignmentDetail(a.id);
      await refreshAll();
    } else {
      const err = await res.json().catch(() => ({ detail: "Action failed" }));
      setErrorMsg(err.detail || "Action failed");
    }
  }

  async function updatePlaybookStep(a: PwaAssignment, actionId: string, status: string) {
    setErrorMsg("");
    const exeVer = a.playbook_execution?.version;
    const reason = (stepReason[actionId] || "").trim();
    const res = await fetch(`/api/v1/pwa/assignments/${a.id}/playbook-step`, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ action_id: actionId, status, reason, expected_version: exeVer }),
    });
    if (res.ok) {
      await loadAssignmentDetail(a.id);
    } else {
      const err = await res.json().catch(() => ({ detail: "Step update failed" }));
      setErrorMsg(err.detail || "Step update failed");
    }
  }

  async function sendCommunication(e: React.FormEvent) {
    e.preventDefault();
    if (!selected || !commMsg.trim()) return;
    setErrorMsg("");
    if (!navigator.onLine) {
      enqueueOffline({
        kind: "communication",
        assignment_id: selected.id,
        payload: { comm_type: commType, message: commMsg.trim() },
      });
      setCommMsg("");
      return;
    }
    const res = await fetch(`/api/v1/pwa/assignments/${selected.id}/communicate`, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ comm_type: commType, message: commMsg.trim() }),
    });
    if (res.ok) {
      setCommMsg("");
      await loadAssignmentDetail(selected.id);
    }
  }

  async function updateAvailability(newStatus: string) {
    if (!navigator.onLine) {
      enqueueOffline({ kind: "availability", payload: { availability_status: newStatus } });
      return;
    }
    const res = await fetch("/api/v1/pwa/availability", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ availability_status: newStatus }),
    });
    if (res.ok) await refreshAll();
  }

  async function enablePush() {
    setPushStatusMsg("");
    if (!("Notification" in window)) {
      setPushStatusMsg("Browser notifications are not supported on this device.");
      return;
    }
    const perm = await Notification.requestPermission();
    if (perm !== "granted") {
      setPushStatusMsg("Browser/OS notification permission was not granted.");
      return;
    }
    if (!homeData?.push.vapid_configured) {
      setPushStatusMsg("Permission granted. Server VAPID keys not configured yet — using in-app alerts.");
      return;
    }
    const reg = await navigator.serviceWorker.ready;
    const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: homeData.push.vapid_public_key });
    const json = sub.toJSON();
    await fetch("/api/v1/pwa/push/subscribe", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({
        endpoint: sub.endpoint,
        p256dh: json.keys?.p256dh || "",
        auth: json.keys?.auth || "",
      }),
    });
    setPushStatusMsg("Web Push subscription saved.");
    await refreshAll();
  }

  if (!token) {
    return (
      <div className="min-h-screen bg-[#090d16] text-slate-100 flex items-center justify-center p-4">
        <form onSubmit={handleLogin} className="w-full max-w-sm rounded-2xl border border-slate-800 bg-slate-900 p-6 space-y-4">
          <div className="flex items-center gap-2.5 text-emerald-400">
            <ShieldAlert className="w-6 h-6" />
            <div>
              <h1 className="text-base font-bold text-white">Emergency Response &amp; Dispatch</h1>
              <p className="text-[11px] text-slate-400">Authorized Mobile Field Access</p>
            </div>
          </div>
          {authError && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
              {authError}
            </div>
          )}
          <input
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="Responder Username"
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-3 text-sm text-white"
            required
          />
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Password"
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-3 text-sm text-white"
            required
          />
          <button
            type="submit"
            className="w-full flex items-center justify-center gap-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 py-3 text-sm font-semibold text-white"
          >
            <Lock className="w-4 h-4" /> Sign In to Responder PWA
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#090d16] text-slate-100 pb-24 max-w-lg mx-auto border-x border-slate-900">
      {/* Top Bar */}
      <header className="sticky top-0 z-20 bg-slate-950/90 backdrop-blur border-b border-slate-800 px-4 py-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <ShieldAlert className="w-5 h-5 text-emerald-400" />
          <span className="text-sm font-bold text-white">CG Responder</span>
        </div>
        <div className="flex items-center gap-2">
          {installPrompt && (
            <button
              onClick={() => installPrompt.prompt()}
              className="inline-flex items-center gap-1 rounded-lg bg-emerald-600/20 border border-emerald-500/40 px-2.5 py-1 text-[11px] text-emerald-300"
            >
              <Download className="w-3.5 h-3.5" /> Install
            </button>
          )}
          <span
            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-medium ${
              online ? "bg-emerald-500/15 text-emerald-300" : "bg-amber-500/20 text-amber-300"
            }`}
          >
            {online ? <Wifi className="w-3 h-3" /> : <WifiOff className="w-3 h-3" />}
            {online ? "Online" : "Offline"}
          </span>
        </div>
      </header>

      {/* Offline & Sync Banners */}
      {!online && (
        <div className="bg-amber-500/15 border-b border-amber-500/30 px-4 py-2 text-xs text-amber-200">
          Offline mode active. Updates will be queued locally and validated by the server when connectivity returns.
        </div>
      )}
      {queue.length > 0 && (
        <div className="bg-sky-500/15 border-b border-sky-500/30 px-4 py-2 text-xs text-sky-200 flex items-center justify-between">
          <span>{queue.length} queued update(s) pending server confirmation</span>
          {online && (
            <button onClick={syncQueue} className="inline-flex items-center gap-1 underline font-semibold">
              <RefreshCw className="w-3 h-3" /> Sync Now
            </button>
          )}
        </div>
      )}
      {syncMsg && <div className="bg-slate-900 px-4 py-2 text-xs text-emerald-300 border-b border-slate-800">{syncMsg}</div>}
      {errorMsg && <div className="bg-rose-500/15 px-4 py-2 text-xs text-rose-200 border-b border-rose-500/30">{errorMsg}</div>}

      <main className="p-4 space-y-4">
        {selected ? (
          /* Incident & Assignment Detail View */
          <div className="space-y-4">
            <button onClick={() => setSelected(null)} className="inline-flex items-center gap-1 text-xs text-sky-400 font-medium">
              <ChevronLeft className="w-4 h-4" /> Back to Assignments
            </button>

            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="font-mono font-bold text-emerald-300">{selected.incident_code}</span>
                <span className="rounded bg-rose-500/20 px-2 py-0.5 text-rose-300 uppercase font-semibold">
                  {selected.incident_severity}
                </span>
              </div>
              <h2 className="text-base font-bold text-white">{selected.incident_title}</h2>
              <p className="text-xs text-slate-300">{selected.incident_summary || "No additional summary."}</p>
              <div className="text-[11px] text-slate-400 space-y-0.5 pt-1">
                <div>Responsibility: <strong className="text-white">{selected.responsibility}</strong></div>
                <div>Zone: <strong className="text-slate-200">{selected.zone_id || "Unspecified"}</strong> · Supervisor: <strong className="text-slate-200">{selected.authorized_by || "Control Room"}</strong></div>
                <div>Status: <strong className="text-amber-300 uppercase">{selected.status.replace("_", " ")}</strong> (v{selected.version})</div>
              </div>
            </div>

            {/* Large Touch-Friendly Assignment Actions */}
            <div className="grid grid-cols-2 gap-2">
              {selected.status === "dispatched" && (
                <button onClick={() => performAction(selected, "acknowledged")} className="rounded-xl bg-sky-600 py-3 text-xs font-semibold text-white">
                  Acknowledge
                </button>
              )}
              {(selected.status === "dispatched" || selected.status === "acknowledged") && (
                <>
                  <button onClick={() => performAction(selected, "accepted")} className="rounded-xl bg-emerald-600 py-3 text-xs font-semibold text-white flex items-center justify-center gap-1">
                    <CheckCircle2 className="w-4 h-4" /> Accept
                  </button>
                  <button onClick={() => setShowRejectBox((v) => !v)} className="rounded-xl bg-rose-600/20 border border-rose-500/40 py-3 text-xs font-semibold text-rose-300 flex items-center justify-center gap-1">
                    <XCircle className="w-4 h-4" /> Reject
                  </button>
                </>
              )}
              {selected.status === "accepted" && (
                <button onClick={() => performAction(selected, "en_route")} className="rounded-xl bg-indigo-600 py-3 text-xs font-semibold text-white flex items-center justify-center gap-1">
                  <Navigation className="w-4 h-4" /> En Route
                </button>
              )}
              {(selected.status === "accepted" || selected.status === "en_route") && (
                <button onClick={() => performAction(selected, "on_scene")} className="rounded-xl bg-teal-600 py-3 text-xs font-semibold text-white flex items-center justify-center gap-1">
                  <MapPin className="w-4 h-4" /> On Scene
                </button>
              )}
              {(selected.status === "on_scene" || selected.status === "assisting" || selected.status === "accepted") && (
                <button onClick={() => performAction(selected, "completed")} className="col-span-2 rounded-xl bg-emerald-600 py-3 text-xs font-semibold text-white">
                  Mark Task Completed
                </button>
              )}
            </div>

            {showRejectBox && (
              <div className="rounded-xl border border-rose-500/40 bg-slate-900 p-3 space-y-2">
                <input
                  value={rejectReason}
                  onChange={(e) => setRejectReason(e.target.value)}
                  placeholder="Mandatory rejection reason..."
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                />
                <button
                  onClick={() => rejectReason.trim() && performAction(selected, "rejected", rejectReason.trim())}
                  className="w-full rounded-lg bg-rose-600 py-2 text-xs font-semibold text-white"
                >
                  Confirm Rejection
                </button>
              </div>
            )}

            {/* Playbook Checklist */}
            {selected.playbook_execution && (
              <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-2.5">
                <div className="text-xs font-bold text-emerald-300">Playbook Checklist</div>
                {selected.playbook_execution.actions.map((act) => (
                  <div key={act.id} className="rounded-xl border border-slate-800 bg-slate-950 p-3 space-y-2 text-xs">
                    <div className="flex justify-between gap-2">
                      <span className="font-semibold text-white">#{act.step_order} {act.title}</span>
                      <span className="text-amber-300 uppercase text-[10px]">{act.status}</span>
                    </div>
                    {act.instruction && <p className="text-[11px] text-slate-400">{act.instruction}</p>}
                    {act.status !== "completed" && act.status !== "skipped" && (
                      <div className="flex flex-wrap gap-1.5">
                        {act.status === "pending" && (
                          <button onClick={() => updatePlaybookStep(selected, act.id, "in_progress")} className="rounded bg-sky-600 px-2.5 py-1.5 text-[11px] text-white">
                            Start
                          </button>
                        )}
                        {act.status === "in_progress" && (
                          <button onClick={() => updatePlaybookStep(selected, act.id, "completed")} className="rounded bg-emerald-600 px-2.5 py-1.5 text-[11px] text-white">
                            Complete
                          </button>
                        )}
                        {act.requires_approval && act.approval_status === "pending" && (
                          <button onClick={() => updatePlaybookStep(selected, act.id, "request_approval")} className="rounded bg-amber-600/20 border border-amber-500/40 px-2.5 py-1.5 text-[11px] text-amber-300">
                            Request Approval
                          </button>
                        )}
                        <input
                          value={stepReason[act.id] || ""}
                          onChange={(e) => setStepReason((p) => ({ ...p, [act.id]: e.target.value }))}
                          placeholder="Blocked reason..."
                          className="flex-1 rounded border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-white"
                        />
                        <button onClick={() => updatePlaybookStep(selected, act.id, "blocked")} className="rounded border border-rose-500/40 px-2 py-1 text-[11px] text-rose-300">
                          Block
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}

            {/* Structured Communication */}
            <form onSubmit={sendCommunication} className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-2.5">
              <div className="text-xs font-bold text-white">Structured Communication</div>
              <select value={commType} onChange={(e) => setCommType(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white">
                <option value="operational_note">Operational Note</option>
                <option value="request_assistance">Request Assistance</option>
                <option value="notify_supervisor">Notify Supervisor</option>
                <option value="report_blocked">Report Blocked Task</option>
                <option value="request_reassignment">Request Reassignment</option>
              </select>
              <div className="flex gap-2">
                <input value={commMsg} onChange={(e) => setCommMsg(e.target.value)} placeholder="Message to control room..." className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" required />
                <button type="submit" className="rounded-lg bg-sky-600 px-3 py-2 text-xs text-white"><Send className="w-4 h-4" /></button>
              </div>
            </form>
          </div>
        ) : tab === "home" ? (
          /* Home Screen */
          <div className="space-y-4">
            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <div className="text-base font-bold text-white">{homeData?.responder.name || "Responder"}</div>
                  <div className="text-xs text-sky-300 uppercase">{homeData?.responder.team.replace("_", " ")} · {homeData?.responder.role}</div>
                </div>
                <select
                  value={homeData?.responder.availability_status || "available"}
                  onChange={(e) => updateAvailability(e.target.value)}
                  className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-emerald-300 font-semibold"
                >
                  <option value="available">Available</option>
                  <option value="busy">Busy</option>
                  <option value="unavailable">Unavailable</option>
                  <option value="off_duty">Off Duty</option>
                </select>
              </div>

              <div className="grid grid-cols-2 gap-2.5">
                <div className="rounded-xl bg-slate-950 border border-slate-800 p-3">
                  <div className="text-[11px] text-slate-400">Active Assignments</div>
                  <div className="text-2xl font-bold text-white">{homeData?.active_assignment_count ?? 0}</div>
                </div>
                <div className="rounded-xl bg-slate-950 border border-slate-800 p-3">
                  <div className="text-[11px] text-slate-400">Pending Ack</div>
                  <div className="text-2xl font-bold text-amber-300">{homeData?.pending_acknowledgement_count ?? 0}</div>
                </div>
              </div>
            </div>

            <div className="space-y-2">
              <h2 className="text-xs font-bold uppercase text-slate-400">Priority Assignments</h2>
              {(homeData?.priority_assignments || []).map((a) => (
                <button
                  key={a.id}
                  onClick={() => loadAssignmentDetail(a.id)}
                  className="w-full text-left rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-1 hover:border-emerald-500/50"
                >
                  <div className="flex justify-between text-xs">
                    <span className="font-mono text-emerald-300">{a.incident_code}</span>
                    <span className="uppercase text-amber-300 font-semibold">{a.status.replace("_", " ")}</span>
                  </div>
                  <div className="text-sm font-semibold text-white">{a.incident_title}</div>
                  <div className="text-xs text-slate-400">{a.responsibility} · Zone: {a.zone_id || "—"}</div>
                </button>
              ))}
              {(homeData?.priority_assignments || []).length === 0 && (
                <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4 text-xs text-slate-400">
                  No active assignments right now.
                </div>
              )}
            </div>

            <div className="space-y-2">
              <h2 className="text-xs font-bold uppercase text-slate-400">Latest Notifications</h2>
              {(homeData?.notifications || []).map((n) => (
                <div key={n.id} className="rounded-xl border border-slate-800 bg-slate-900/60 px-3 py-2.5 text-xs flex justify-between">
                  <span className="text-slate-200">{n.preview}</span>
                  <span className="text-[10px] text-slate-400 uppercase">{n.delivery_status}</span>
                </div>
              ))}
            </div>
          </div>
        ) : tab === "assignments" ? (
          /* My Assignments Tab */
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold text-white">My Assignments</h2>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
              >
                <option value="">All</option>
                <option value="dispatched">Pending Ack</option>
                <option value="accepted">Accepted</option>
                <option value="on_scene">On Scene</option>
                <option value="completed">Completed</option>
              </select>
            </div>
            {assignments.map((a) => (
              <button
                key={a.id}
                onClick={() => loadAssignmentDetail(a.id)}
                className="w-full text-left rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-1"
              >
                <div className="flex justify-between text-xs">
                  <span className="font-mono text-emerald-300">{a.incident_code} · {a.incident_severity}</span>
                  <span className="uppercase text-amber-300">{a.status.replace("_", " ")}</span>
                </div>
                <div className="text-sm font-semibold text-white">{a.incident_title}</div>
                <div className="text-xs text-slate-400">{a.responsibility} · Zone {a.zone_id || "—"}</div>
              </button>
            ))}
            {assignments.length === 0 && <div className="text-xs text-slate-400">No assignments found.</div>}
          </div>
        ) : (
          /* Profile & Availability Tab */
          <div className="space-y-4">
            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-2 text-xs">
              <div className="text-base font-bold text-white">{homeData?.responder.name}</div>
              <div className="text-slate-300">Team: <strong>{homeData?.responder.team}</strong> · Role: <strong>{homeData?.responder.role}</strong></div>
              <div className="text-slate-300">Venue: <strong>{homeData?.responder.venue_id || "Default"}</strong></div>
              <div className="flex flex-wrap gap-1 pt-1">
                {(homeData?.responder.skills || []).map((s) => (
                  <span key={s} className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-sky-300">{s}</span>
                ))}
              </div>
            </div>

            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-2 text-xs">
              <div className="font-semibold text-white flex items-center gap-2"><Bell className="w-4 h-4 text-emerald-400" /> Push Notifications</div>
              <p className="text-slate-400">Browser and OS notification permissions are required for background alerts. VAPID configured: {homeData?.push.vapid_configured ? "Yes" : "No (in-app fallback active)"}.</p>
              <button onClick={enablePush} className="w-full rounded-xl bg-sky-600 py-2.5 text-xs font-semibold text-white">
                Enable Push Notifications
              </button>
              {pushStatusMsg && <div className="text-[11px] text-emerald-300">{pushStatusMsg}</div>}
            </div>

            <button onClick={handleLogout} className="w-full flex items-center justify-center gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 py-3 text-xs font-semibold text-rose-300">
              <LogOut className="w-4 h-4" /> Sign Out
            </button>
          </div>
        )}
      </main>

      {/* Bottom Navigation */}
      <nav className="fixed bottom-0 left-1/2 -translate-x-1/2 w-full max-w-lg bg-slate-950/95 backdrop-blur border-t border-slate-800 grid grid-cols-3 py-2 z-30">
        <button onClick={() => { setSelected(null); setTab("home"); }} className={`flex flex-col items-center gap-1 py-1 text-[11px] ${tab === "home" ? "text-emerald-400 font-semibold" : "text-slate-400"}`}>
          <Home className="w-5 h-5" /> Home
        </button>
        <button onClick={() => { setSelected(null); setTab("assignments"); }} className={`flex flex-col items-center gap-1 py-1 text-[11px] ${tab === "assignments" ? "text-emerald-400 font-semibold" : "text-slate-400"}`}>
          <ClipboardList className="w-5 h-5" /> Assignments
        </button>
        <button onClick={() => { setSelected(null); setTab("profile"); }} className={`flex flex-col items-center gap-1 py-1 text-[11px] ${tab === "profile" ? "text-emerald-400 font-semibold" : "text-slate-400"}`}>
          <User className="w-5 h-5" /> Profile
        </button>
      </nav>
    </div>
  );
}
