import { useEffect, useState } from "react";
import { Check, KeyRound, Shield, UserCheck, Users } from "lucide-react";

interface UserProfile {
  id: string;
  username: string;
  full_name: string;
  email: string;
  role: string;
  is_active: boolean;
  totp_enabled: boolean;
  created_at: string | null;
  last_login_at: string | null;
}

export function AccountPanel({ token }: { token: string }) {
  const [me, setMe] = useState<UserProfile | null>(null);
  const [users, setUsers] = useState<UserProfile[]>([]);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [totpSecret, setTotpSecret] = useState<string | null>(null);
  const [totpCode, setTotpCode] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const authHeaders = { Authorization: `Bearer ${token}` };

  async function loadAll() {
    const [meRes, uRes] = await Promise.all([
      fetch("/api/v1/auth/me", { headers: authHeaders }),
      fetch("/api/v1/auth/users", { headers: authHeaders }),
    ]);
    if (meRes.ok) {
      const m: UserProfile = await meRes.json();
      setMe(m);
      setFullName(m.full_name || "");
      setEmail(m.email || "");
    }
    if (uRes.ok) {
      const data = await uRes.json();
      setUsers(data.items || []);
    }
  }

  useEffect(() => {
    loadAll();
  }, [token]);

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    const res = await fetch("/api/v1/auth/me", {
      method: "PATCH",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ full_name: fullName.trim(), email: email.trim() }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      setErr(data.detail || "Failed to update profile");
      return;
    }
    setMe(data);
    setMsg("Profile updated.");
    loadAll();
  }

  async function startTotp() {
    setMsg(null);
    setErr(null);
    const res = await fetch("/api/v1/auth/totp/setup", { method: "POST", headers: authHeaders });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      setErr(data.detail || "Unable to start 2FA setup");
      return;
    }
    setTotpSecret(data.secret);
  }

  async function verifyTotp(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    const res = await fetch("/api/v1/auth/totp/verify", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ code: totpCode.trim() }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      setErr(data.detail || "Invalid 2FA code");
      return;
    }
    setTotpSecret(null);
    setTotpCode("");
    setMsg("Two-factor authentication enabled.");
    loadAll();
  }

  async function updateUser(userId: string, patch: { role?: string; is_active?: boolean }) {
    setMsg(null);
    setErr(null);
    const res = await fetch(`/api/v1/auth/users/${userId}`, {
      method: "PATCH",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      setErr(data.detail || "Failed to update user");
      return;
    }
    setMsg(`Updated ${data.username} (${data.role}).`);
    loadAll();
  }

  const canManageUsers = me?.role === "super_admin" || me?.role === "venue_admin";

  return (
    <div className="space-y-6">
      {(msg || err) && (
        <div
          className={`rounded-xl border px-4 py-2.5 text-xs ${
            err
              ? "border-rose-500/40 bg-rose-500/10 text-rose-300"
              : "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
          }`}
        >
          {err || msg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <form onSubmit={saveProfile} className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <UserCheck className="w-4 h-4 text-emerald-400" />
              My Account Profile
            </h2>
            {me && (
              <span className="text-[11px] uppercase font-semibold px-2 py-0.5 rounded bg-sky-500/15 text-sky-300">
                {me.role}
              </span>
            )}
          </div>

          <div>
            <label className="block text-xs text-slate-400 mb-1">Username</label>
            <input
              value={me?.username || ""}
              disabled
              className="w-full rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs text-slate-400"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Full Name</label>
            <input
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              minLength={2}
              required
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Email Address</label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            />
          </div>

          <button
            type="submit"
            className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-4 py-2 text-xs font-semibold text-white"
          >
            <Check className="w-3.5 h-3.5" /> Save Profile
          </button>
        </form>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
          <h2 className="text-sm font-semibold text-white flex items-center gap-2">
            <KeyRound className="w-4 h-4 text-amber-400" />
            Security &amp; Two-Factor Auth (TOTP)
          </h2>
          <p className="text-xs text-slate-400">
            Status:{" "}
            <span className={me?.totp_enabled ? "text-emerald-300 font-semibold" : "text-slate-300"}>
              {me?.totp_enabled ? "2FA Enabled" : "Not Enabled"}
            </span>
          </p>

          {!me?.totp_enabled && !totpSecret && (
            <button
              type="button"
              onClick={startTotp}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-700 hover:bg-slate-800 px-3.5 py-2 text-xs text-white"
            >
              <Shield className="w-3.5 h-3.5 text-emerald-400" /> Enable 2FA TOTP
            </button>
          )}

          {totpSecret && (
            <form onSubmit={verifyTotp} className="space-y-3 rounded-lg border border-slate-800 bg-slate-950 p-3">
              <div className="text-xs text-slate-300">
                Add this secret to your authenticator app: <code className="text-emerald-300">{totpSecret}</code>
              </div>
              <div className="flex items-center gap-2">
                <input
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value)}
                  placeholder="6-digit verification code"
                  required
                  className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
                />
                <button
                  type="submit"
                  className="rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-white"
                >
                  Verify
                </button>
              </div>
            </form>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <Users className="w-4 h-4 text-sky-400" />
            Registered Operators &amp; Roles ({users.length})
          </h3>
          {!canManageUsers && (
            <span className="text-[11px] text-slate-400">Read-only (requires Super/Venue Admin to edit roles)</span>
          )}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="py-2 pr-3">Username</th>
                <th className="py-2 pr-3">Name</th>
                <th className="py-2 pr-3">Email</th>
                <th className="py-2 pr-3">Role</th>
                <th className="py-2 pr-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {users.map((u) => (
                <tr key={u.id} className="text-slate-200">
                  <td className="py-2.5 pr-3 font-medium text-white">{u.username}</td>
                  <td className="py-2.5 pr-3">{u.full_name || "—"}</td>
                  <td className="py-2.5 pr-3">{u.email || "—"}</td>
                  <td className="py-2.5 pr-3">
                    {canManageUsers ? (
                      <select
                        value={u.role}
                        onChange={(e) => updateUser(u.id, { role: e.target.value })}
                        className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
                      >
                        <option value="super_admin">super_admin</option>
                        <option value="venue_admin">venue_admin</option>
                        <option value="operator">operator</option>
                        <option value="supervisor">supervisor</option>
                      </select>
                    ) : (
                      <span className="uppercase text-[11px] text-sky-300">{u.role}</span>
                    )}
                  </td>
                  <td className="py-2.5 pr-3">
                    {canManageUsers && u.id !== me?.id ? (
                      <button
                        type="button"
                        onClick={() => updateUser(u.id, { is_active: !u.is_active })}
                        className={`px-2 py-0.5 rounded text-[11px] font-semibold ${
                          u.is_active
                            ? "bg-emerald-500/15 text-emerald-300"
                            : "bg-rose-500/15 text-rose-300"
                        }`}
                      >
                        {u.is_active ? "Active" : "Disabled"}
                      </button>
                    ) : (
                      <span className={u.is_active ? "text-emerald-300" : "text-rose-300"}>
                        {u.is_active ? "Active" : "Disabled"}
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
