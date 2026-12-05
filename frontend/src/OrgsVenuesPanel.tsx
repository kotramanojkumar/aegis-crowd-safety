import { useEffect, useState } from "react";
import { Building2, Plus, Shield, Users, FileCheck, Mail, Globe } from "lucide-react";

interface OrgItem {
  id: string;
  code: string;
  name: string;
  status: string;
  created_at: string | null;
}

interface VenueCompareItem {
  venue: {
    id: string;
    organization_id: string | null;
    code: string;
    name: string;
    venue_type: string;
    address: string;
    capacity: number;
    operating_status: string;
  };
  cameras_total: number;
  cameras_online: number;
  active_incidents: number;
  available_responders: number;
  effective_config: {
    default_density_limit: number;
    escalation_minutes: number;
    source_chain: string[];
  };
}

interface RoleItem {
  id: string;
  code: string;
  name: string;
  scope: string;
  permissions: string[];
}

interface AuditItem {
  id: number;
  actor: string;
  action: string;
  target_type: string;
  target_id: string;
  created_at: string | null;
}

export function OrgsVenuesPanel({
  token,
  activeVenueId,
  onVenuesUpdated,
}: {
  token: string;
  activeVenueId: string;
  onVenuesUpdated?: () => void;
}) {
  const [orgs, setOrgs] = useState<OrgItem[]>([]);
  const [venueCompare, setVenueCompare] = useState<VenueCompareItem[]>([]);
  const [roles, setRoles] = useState<RoleItem[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditItem[]>([]);
  const [errorMsg, setErrorMsg] = useState("");
  const [infoMsg, setInfoMsg] = useState("");

  // Org form
  const [orgCode, setOrgCode] = useState("");
  const [orgName, setOrgName] = useState("");

  // Venue form
  const [vOrgId, setVOrgId] = useState("");
  const [vName, setVName] = useState("");
  const [vType, setVType] = useState("stadium");
  const [vAddress, setVAddress] = useState("");
  const [vCapacity, setVCapacity] = useState(1000);

  // Invite form
  const [invEmail, setInvEmail] = useState("");
  const [invRole, setInvRole] = useState("operator");
  const [invVenue, setInvVenue] = useState("");

  const authHeaders = { Authorization: `Bearer ${token}` };

  async function refresh() {
    const [oRes, vRes, rRes, aRes] = await Promise.all([
      fetch("/api/v1/organizations", { headers: authHeaders }),
      fetch("/api/v1/venues/compare", { headers: authHeaders }),
      fetch("/api/v1/rbac/roles", { headers: authHeaders }),
      fetch("/api/v1/audit/events?limit=25", { headers: authHeaders }),
    ]);
    if (oRes.ok) {
      const oList = (await oRes.json()).items || [];
      setOrgs(oList);
      if (!vOrgId && oList.length) setVOrgId(oList[0].id);
    }
    if (vRes.ok) setVenueCompare((await vRes.json()).items || []);
    if (rRes.ok) setRoles((await rRes.json()).items || []);
    if (aRes.ok) setAuditEvents((await aRes.json()).items || []);
  }

  useEffect(() => {
    refresh();
  }, [token, activeVenueId]);

  async function createOrg(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg("");
    setInfoMsg("");
    const res = await fetch("/api/v1/organizations", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ code: orgCode, name: orgName }),
    });
    if (res.ok) {
      setOrgCode("");
      setOrgName("");
      setInfoMsg("Organization created.");
      await refresh();
    } else {
      const err = await res.json().catch(() => ({ detail: "Failed to create organization" }));
      setErrorMsg(err.detail || "Failed to create organization");
    }
  }

  async function createVenue(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg("");
    setInfoMsg("");
    const res = await fetch("/api/v1/venues", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({
        organization_id: vOrgId || null,
        name: vName,
        venue_type: vType,
        address: vAddress,
        capacity: Number(vCapacity) || 500,
      }),
    });
    if (res.ok) {
      setVName("");
      setVAddress("");
      setInfoMsg("Venue created.");
      await refresh();
      onVenuesUpdated?.();
    } else {
      const err = await res.json().catch(() => ({ detail: "Failed to create venue" }));
      setErrorMsg(err.detail || "Failed to create venue");
    }
  }

  async function inviteUser(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg("");
    setInfoMsg("");
    const res = await fetch("/api/v1/users/invite", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({
        email: invEmail,
        role_code: invRole,
        venue_id: invVenue || null,
      }),
    });
    if (res.ok) {
      const data = await res.json();
      setInvEmail("");
      setInfoMsg(`Invitation created for ${data.email} (token: ${data.token})`);
      await refresh();
    } else {
      const err = await res.json().catch(() => ({ detail: "Invitation failed" }));
      setErrorMsg(err.detail || "Invitation failed");
    }
  }

  return (
    <div className="space-y-6">
      {errorMsg && <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">{errorMsg}</div>}
      {infoMsg && <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-200 break-all">{infoMsg}</div>}

      {/* Organizations */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <Globe className="w-4 h-4 text-sky-400" /> Organizations ({orgs.length})
        </h3>
        <form onSubmit={createOrg} className="grid grid-cols-1 md:grid-cols-3 gap-2">
          <input value={orgCode} onChange={(e) => setOrgCode(e.target.value)} placeholder="Org Code (e.g. METRO-OPS)" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" required />
          <input value={orgName} onChange={(e) => setOrgName(e.target.value)} placeholder="Organization Name" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" required />
          <button type="submit" className="inline-flex items-center justify-center gap-1 rounded-lg bg-sky-600 hover:bg-sky-500 px-3 py-2 text-xs font-medium text-white">
            <Plus className="w-3.5 h-3.5" /> Create Organization
          </button>
        </form>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
          {orgs.map((o) => (
            <div key={o.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs">
              <div className="font-mono text-sky-300">{o.code}</div>
              <div className="font-semibold text-white">{o.name}</div>
              <div className="text-[10px] text-emerald-300 uppercase mt-1">{o.status}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Multi-Venue Creation & Comparison */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <Building2 className="w-4 h-4 text-emerald-400" /> Multi-Venue Management & Comparison ({venueCompare.length})
        </h3>
        <form onSubmit={createVenue} className="grid grid-cols-1 md:grid-cols-6 gap-2">
          <select value={vOrgId} onChange={(e) => setVOrgId(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white">
            <option value="">No Org</option>
            {orgs.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
          </select>
          <input value={vName} onChange={(e) => setVName(e.target.value)} placeholder="Venue Name" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" required />
          <input value={vType} onChange={(e) => setVType(e.target.value)} placeholder="Type (stadium, hall)" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          <input value={vAddress} onChange={(e) => setVAddress(e.target.value)} placeholder="Address" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          <input type="number" min={1} value={vCapacity} onChange={(e) => setVCapacity(Number(e.target.value))} placeholder="Capacity" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          <button type="submit" className="inline-flex items-center justify-center gap-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3 py-2 text-xs font-medium text-white">
            <Plus className="w-3.5 h-3.5" /> Add Venue
          </button>
        </form>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {venueCompare.map((item) => (
            <div key={item.venue.id} className={`rounded-lg border p-3.5 text-xs space-y-1.5 ${activeVenueId === item.venue.id ? "border-emerald-500 bg-slate-950" : "border-slate-800 bg-slate-950/60"}`}>
              <div className="flex justify-between">
                <span className="font-semibold text-white">{item.venue.name} ({item.venue.code})</span>
                <span className="uppercase text-emerald-300 text-[10px]">{item.venue.operating_status}</span>
              </div>
              <div className="text-slate-400">{item.venue.venue_type} · Cap: {item.venue.capacity} · {item.venue.address || "No address"}</div>
              <div className="flex flex-wrap gap-3 pt-1 text-[11px]">
                <span>Cameras: <strong className="text-sky-300">{item.cameras_online}/{item.cameras_total}</strong></span>
                <span>Active Incidents: <strong className="text-amber-300">{item.active_incidents}</strong></span>
                <span>Available Responders: <strong className="text-emerald-300">{item.available_responders}</strong></span>
              </div>
              <div className="text-[10px] text-slate-500">
                Config Chain: {item.effective_config.source_chain.join(" → ")} (Density Limit: {item.effective_config.default_density_limit})
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* User Invitation & RBAC Roles */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <Mail className="w-4 h-4 text-amber-400" /> Invite User with Scoped Role
          </h3>
          <form onSubmit={inviteUser} className="space-y-2">
            <input type="email" value={invEmail} onChange={(e) => setInvEmail(e.target.value)} placeholder="User Email" className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" required />
            <div className="grid grid-cols-2 gap-2">
              <select value={invRole} onChange={(e) => setInvRole(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white">
                {roles.map((r) => <option key={r.code} value={r.code}>{r.name}</option>)}
              </select>
              <select value={invVenue} onChange={(e) => setInvVenue(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white">
                <option value="">Platform / Org Scope</option>
                {venueCompare.map((v) => <option key={v.venue.id} value={v.venue.id}>{v.venue.name}</option>)}
              </select>
            </div>
            <button type="submit" className="rounded-lg bg-amber-600 hover:bg-amber-500 px-4 py-2 text-xs font-medium text-white">
              Generate Secure Invite
            </button>
          </form>

          <h4 className="text-xs font-semibold text-slate-300 pt-2 flex items-center gap-1.5">
            <Shield className="w-3.5 h-3.5 text-emerald-400" /> RBAC Roles ({roles.length})
          </h4>
          <div className="space-y-1.5 max-h-60 overflow-y-auto">
            {roles.map((r) => (
              <div key={r.id} className="rounded border border-slate-800 bg-slate-950/60 p-2 text-xs">
                <div className="flex justify-between">
                  <span className="font-semibold text-white">{r.name}</span>
                  <span className="text-[10px] text-sky-300 uppercase">{r.scope}</span>
                </div>
                <div className="text-[10px] text-slate-400 mt-0.5">{r.permissions.length} permissions: {r.permissions.slice(0, 5).join(", ")}{r.permissions.length > 5 ? "..." : ""}</div>
              </div>
            ))}
          </div>
        </div>

        {/* Scoped Audit Log */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <FileCheck className="w-4 h-4 text-teal-400" /> Security & Admin Audit Log
          </h3>
          <div className="space-y-1.5 max-h-80 overflow-y-auto">
            {auditEvents.map((ev) => (
              <div key={ev.id} className="rounded border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs flex justify-between gap-2">
                <div>
                  <span className="text-emerald-300 font-medium">{ev.actor}</span>{" "}
                  <span className="text-slate-300">{ev.action}</span>{" "}
                  <span className="text-slate-500">({ev.target_type})</span>
                </div>
                <span className="text-[10px] text-slate-500">{ev.created_at ? new Date(ev.created_at).toLocaleTimeString() : ""}</span>
              </div>
            ))}
            {auditEvents.length === 0 && <div className="text-xs text-slate-400">No audit events recorded.</div>}
          </div>
        </div>
      </div>
    </div>
  );
}
