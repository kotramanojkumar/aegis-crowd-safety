import { useEffect, useState } from "react";
import { Users, Plus, Send, Trash2 } from "lucide-react";

interface ResponderItem {
  id: string;
  name: string;
  team: string;
  phone: string;
  email: string;
  telegram_chat_id: string;
  available: boolean;
}

interface IncidentOption {
  id: string;
  code: string;
  title: string;
  status: string;
}

export function RespondersPanel({ token }: { token: string }) {
  const [responders, setResponders] = useState<ResponderItem[]>([]);
  const [incidents, setIncidents] = useState<IncidentOption[]>([]);

  const [name, setName] = useState("");
  const [team, setTeam] = useState("security");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [tg, setTg] = useState("");

  const [selectedInc, setSelectedInc] = useState("");
  const [selectedResp, setSelectedResp] = useState("");
  const [dispatchResult, setDispatchResult] = useState<Array<{ responder_name: string; respond_url: string }>>([]);

  const authHeaders = { Authorization: `Bearer ${token}` };

  async function refresh() {
    const [rRes, iRes] = await Promise.all([
      fetch("/api/v1/responders", { headers: authHeaders }),
      fetch("/api/v1/incidents", { headers: authHeaders }),
    ]);
    if (rRes.ok) {
      const rList = (await rRes.json()).items || [];
      setResponders(rList);
      if (!selectedResp && rList.length) setSelectedResp(rList[0].id);
    }
    if (iRes.ok) {
      const iList = (await iRes.json()).items || [];
      setIncidents(iList);
      if (!selectedInc && iList.length) setSelectedInc(iList[0].id);
    }
  }

  useEffect(() => {
    refresh();
  }, [token]);

  async function addResponder(e: React.FormEvent) {
    e.preventDefault();
    const res = await fetch("/api/v1/responders", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ name, team, phone, email, telegram_chat_id: tg }),
    });
    if (res.ok) {
      setName("");
      setPhone("");
      setEmail("");
      setTg("");
      await refresh();
    }
  }

  async function deleteResponder(id: string) {
    await fetch(`/api/v1/responders/${id}`, { method: "DELETE", headers: authHeaders });
    await refresh();
  }

  async function dispatch(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedInc || !selectedResp) return;
    const res = await fetch(`/api/v1/incidents/${selectedInc}/dispatch`, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ responder_id: selectedResp }),
    });
    if (res.ok) {
      const data = await res.json();
      setDispatchResult(data.dispatches || []);
    }
  }

  return (
    <div className="space-y-6">
      <form onSubmit={addResponder} className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <Users className="w-4 h-4 text-sky-400" /> Add Responder Contact (No Login Required)
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-6 gap-2">
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Name" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" required />
          <select value={team} onChange={(e) => setTeam(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white">
            <option value="security">Security</option>
            <option value="medical">Medical</option>
            <option value="fire">Fire</option>
            <option value="police">Police</option>
          </select>
          <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Phone (+91...)" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          <input value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Email" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          <input value={tg} onChange={(e) => setTg(e.target.value)} placeholder="Telegram Chat ID" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          <button type="submit" className="inline-flex items-center justify-center gap-1 rounded-lg bg-sky-600 hover:bg-sky-500 px-3 py-2 text-xs font-medium text-white">
            <Plus className="w-3.5 h-3.5" /> Add Contact
          </button>
        </div>
      </form>

      <form onSubmit={dispatch} className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <Send className="w-4 h-4 text-emerald-400" /> Dispatch Responder to Incident
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
          <select value={selectedInc} onChange={(e) => setSelectedInc(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white">
            {incidents.map((i) => <option key={i.id} value={i.id}>{i.code} — {i.title}</option>)}
          </select>
          <select value={selectedResp} onChange={(e) => setSelectedResp(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white">
            {responders.map((r) => <option key={r.id} value={r.id}>{r.name} ({r.team})</option>)}
          </select>
          <button type="submit" className="inline-flex items-center justify-center gap-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3 py-2 text-xs font-medium text-white">
            <Send className="w-3.5 h-3.5" /> Send One-Time Link
          </button>
        </div>
        {dispatchResult.map((d, idx) => (
          <div key={idx} className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200 flex items-center justify-between gap-2">
            <span>Dispatched <strong>{d.responder_name}</strong>:</span>
            <a href={d.respond_url} target="_blank" rel="noreferrer" className="underline text-sky-300 truncate">{d.respond_url}</a>
          </div>
        ))}
      </form>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-2">
        <h3 className="text-sm font-semibold text-white mb-2">Responder Directory ({responders.length})</h3>
        {responders.map((r) => (
          <div key={r.id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs">
            <div>
              <span className="font-semibold text-white">{r.name}</span>{" "}
              <span className="uppercase text-sky-300">[{r.team}]</span>{" "}
              <span className="text-slate-400">{r.phone || r.email || r.telegram_chat_id || "No channel"}</span>
            </div>
            <button onClick={() => deleteResponder(r.id)} className="text-rose-400 hover:text-rose-300"><Trash2 className="w-3.5 h-3.5" /></button>
          </div>
        ))}
        {responders.length === 0 && <p className="text-xs text-slate-400">No responder contacts added yet.</p>}
      </div>
    </div>
  );
}
