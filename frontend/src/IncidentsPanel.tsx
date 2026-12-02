import { useEffect, useState } from "react";
import { ShieldAlert, Plus, FileText, Paperclip, Search } from "lucide-react";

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
  title: string;
  incident_type: string;
  severity: string;
  status: string;
  summary: string;
  created_at: string;
  events?: IncidentEvent[];
}

const TRANSITIONS: Record<string, string[]> = {
  created: ["acknowledged", "closed"],
  acknowledged: ["assigned", "in_progress", "resolved"],
  assigned: ["in_progress", "resolved"],
  in_progress: ["resolved"],
  resolved: ["closed", "in_progress"],
  closed: [],
};

export function IncidentsPanel({ token }: { token: string }) {
  const [items, setItems] = useState<IncidentItem[]>([]);
  const [selected, setSelected] = useState<IncidentItem | null>(null);
  const [search, setSearch] = useState("");
  const [title, setTitle] = useState("");
  const [severity, setSeverity] = useState("warning");
  const [summary, setSummary] = useState("");
  const [noteText, setNoteText] = useState("");
  const [noteFile, setNoteFile] = useState<File | null>(null);
  const [view, setView] = useState<"board" | "list">("board");

  const authHeaders = { Authorization: `Bearer ${token}` };

  async function refresh() {
    const qs = search.trim() ? `?q=${encodeURIComponent(search.trim())}` : "";
    const res = await fetch(`/api/v1/incidents${qs}`, { headers: authHeaders });
    if (res.ok) setItems((await res.json()).items || []);
  }

  async function loadDetail(id: string) {
    const res = await fetch(`/api/v1/incidents/${id}`, { headers: authHeaders });
    if (res.ok) setSelected(await res.json());
  }

  useEffect(() => {
    refresh();
  }, [token, search]);

  async function createIncident(e: React.FormEvent) {
    e.preventDefault();
    const res = await fetch("/api/v1/incidents", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ title, severity, summary }),
    });
    if (res.ok) {
      const created = await res.json();
      setTitle("");
      setSummary("");
      setSelected(created);
      await refresh();
    }
  }

  async function transition(id: string, to_status: string) {
    const res = await fetch(`/api/v1/incidents/${id}/transition`, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ to_status }),
    });
    if (res.ok) {
      setSelected(await res.json());
      await refresh();
    }
  }

  async function addNote(e: React.FormEvent) {
    e.preventDefault();
    if (!selected) return;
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
      <form onSubmit={createIncident} className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <ShieldAlert className="w-4 h-4 text-rose-400" /> Log Manual Incident
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-5 gap-2">
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Incident Title" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white md:col-span-2" required />
          <select value={severity} onChange={(e) => setSeverity(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white">
            <option value="info">Info</option>
            <option value="warning">Warning</option>
            <option value="critical">Critical</option>
          </select>
          <input value={summary} onChange={(e) => setSummary(e.target.value)} placeholder="Summary" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          <button type="submit" className="inline-flex items-center justify-center gap-1 rounded-lg bg-rose-600 hover:bg-rose-500 px-3 py-2 text-xs font-medium text-white">
            <Plus className="w-3.5 h-3.5" /> Create Incident
          </button>
        </div>
      </form>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by code or title..."
            className="pl-8 pr-3 py-1.5 rounded-lg border border-slate-700 bg-slate-900 text-xs text-white"
          />
        </div>
        <div className="flex gap-2 text-xs">
          <button onClick={() => setView("board")} className={`px-3 py-1.5 rounded-lg border ${view === "board" ? "border-emerald-500 text-emerald-300 bg-emerald-500/10" : "border-slate-700 text-slate-300"}`}>Kanban</button>
          <button onClick={() => setView("list")} className={`px-3 py-1.5 rounded-lg border ${view === "list" ? "border-emerald-500 text-emerald-300 bg-emerald-500/10" : "border-slate-700 text-slate-300"}`}>List</button>
        </div>
      </div>

      {view === "board" ? (
        <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-6 gap-3">
          {columns.map((col) => (
            <div key={col} className="rounded-xl border border-slate-800 bg-slate-900/50 p-3 space-y-2">
              <div className="text-[11px] font-semibold uppercase text-slate-400">{col.replace("_", " ")}</div>
              {items.filter((i) => i.status === col).map((inc) => (
                <button
                  key={inc.id}
                  onClick={() => loadDetail(inc.id)}
                  className="w-full text-left rounded-lg border border-slate-800 bg-slate-950/80 p-2.5 hover:border-emerald-500/50 space-y-1"
                >
                  <div className="text-[10px] text-slate-400">{inc.code} · {inc.severity}</div>
                  <div className="text-xs font-medium text-white line-clamp-2">{inc.title}</div>
                </button>
              ))}
            </div>
          ))}
        </div>
      ) : (
        <div className="space-y-2">
          {items.map((inc) => (
            <div key={inc.id} onClick={() => loadDetail(inc.id)} className="cursor-pointer rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3 flex items-center justify-between text-xs hover:border-emerald-500/50">
              <div><span className="font-semibold text-white">{inc.code}</span> — {inc.title}</div>
              <span className="uppercase text-amber-300">{inc.status}</span>
            </div>
          ))}
        </div>
      )}

      {selected && (
        <div className="rounded-xl border border-slate-700 bg-slate-900 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-xs text-slate-400">{selected.code} · {selected.severity.toUpperCase()} · Status: <strong className="text-white">{selected.status}</strong></div>
              <h3 className="text-base font-semibold text-white">{selected.title}</h3>
              {selected.summary && <p className="text-xs text-slate-300 mt-1">{selected.summary}</p>}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {(TRANSITIONS[selected.status] || []).map((next) => (
                <button
                  key={next}
                  onClick={() => transition(selected.id, next)}
                  className="rounded-lg bg-emerald-600/20 border border-emerald-500/40 px-2.5 py-1 text-xs text-emerald-300 hover:bg-emerald-600/30"
                >
                  Move to {next.replace("_", " ")}
                </button>
              ))}
              <button
                onClick={() => downloadPdf(selected)}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1 text-xs text-slate-200 hover:bg-slate-800"
              >
                <FileText className="w-3.5 h-3.5 text-sky-400" /> PDF Report
              </button>
            </div>
          </div>

          <div className="border-t border-slate-800 pt-3 space-y-2">
            <div className="text-xs font-semibold text-slate-300">Timeline</div>
            {(selected.events || []).map((ev) => (
              <div key={ev.id} className="text-xs text-slate-300 flex items-center justify-between bg-slate-950/60 rounded px-3 py-1.5">
                <div>
                  <span className="text-emerald-300 font-medium">{ev.actor_label}</span> ({ev.event_type}): {ev.note}
                </div>
                {ev.attachment_key && (
                  <a href={`/api/v1/media/${ev.attachment_key}?token=${encodeURIComponent(token)}`} target="_blank" rel="noreferrer" className="text-sky-400 underline">
                    Attachment
                  </a>
                )}
              </div>
            ))}
          </div>

          <form onSubmit={addNote} className="flex flex-wrap items-center gap-2 pt-2">
            <input value={noteText} onChange={(e) => setNoteText(e.target.value)} placeholder="Add timeline note..." className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white" required />
            <label className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-slate-300 cursor-pointer">
              <Paperclip className="w-3.5 h-3.5" /> {noteFile ? noteFile.name : "Attach"}
              <input type="file" onChange={(e) => setNoteFile(e.target.files?.[0] || null)} className="hidden" />
            </label>
            <button type="submit" className="rounded-lg bg-sky-600 hover:bg-sky-500 px-3 py-1.5 text-xs text-white">Post Note</button>
          </form>
        </div>
      )}
    </div>
  );
}
