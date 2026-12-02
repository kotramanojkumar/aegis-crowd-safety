import { useEffect, useState } from "react";
import { ShieldAlert, Check, XCircle, MapPin } from "lucide-react";

interface ResponderSummary {
  dispatch_status: string;
  eta_minutes: number | null;
  responder: { name: string; team: string };
  incident: { code: string; title: string; severity: string; status: string; summary: string };
}

export function ResponderPage({ token }: { token: string }) {
  const [data, setData] = useState<ResponderSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [eta, setEta] = useState(5);
  const [note, setNote] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  async function load() {
    const res = await fetch(`/api/v1/respond/${encodeURIComponent(token)}`);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      setError(err.detail || "Invalid or expired response link");
      return;
    }
    setData(await res.json());
  }

  useEffect(() => {
    load();
  }, [token]);

  async function sendAction(action: "accept" | "decline" | "reached" | "note") {
    let lat: number | undefined;
    let lng: number | undefined;
    if (navigator.geolocation) {
      await new Promise<void>((resolve) => {
        navigator.geolocation.getCurrentPosition(
          (pos) => {
            lat = pos.coords.latitude;
            lng = pos.coords.longitude;
            resolve();
          },
          () => resolve(),
          { timeout: 1500 }
        );
      });
    }
    const res = await fetch(`/api/v1/respond/${encodeURIComponent(token)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, eta_minutes: Number(eta), note, lat, lng }),
    });
    if (res.ok) {
      setFeedback(`Updated status (${action}). Control room notified.`);
      setNote("");
      await load();
    }
  }

  if (error) {
    return (
      <div className="min-h-screen bg-slate-950 text-rose-300 flex items-center justify-center p-4 text-sm">
        {error}
      </div>
    );
  }

  if (!data) {
    return <div className="min-h-screen bg-slate-950 text-slate-400 flex items-center justify-center text-sm">Loading dispatch...</div>;
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 p-4 flex items-center justify-center">
      <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900 p-6 space-y-4">
        <div className="flex items-center gap-2 text-rose-400">
          <ShieldAlert className="w-5 h-5" />
          <span className="text-xs font-semibold uppercase">{data.incident.severity} · {data.incident.code}</span>
        </div>
        <div>
          <h1 className="text-lg font-semibold text-white">{data.incident.title}</h1>
          <p className="text-xs text-slate-300 mt-1">{data.incident.summary || "No additional summary."}</p>
        </div>
        <div className="rounded-lg bg-slate-950 border border-slate-800 p-3 text-xs space-y-1">
          <div>Responder: <strong className="text-white">{data.responder.name}</strong> ({data.responder.team})</div>
          <div>Dispatch Status: <strong className="text-emerald-300 uppercase">{data.dispatch_status}</strong></div>
          <div>Incident Status: <strong className="text-amber-300 uppercase">{data.incident.status}</strong></div>
        </div>

        <div className="space-y-2">
          <label className="block text-xs text-slate-400">ETA (minutes)</label>
          <input type="number" min={0} max={240} value={eta} onChange={(e) => setEta(Number(e.target.value))} className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Field note (optional)..." className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
        </div>

        <div className="grid grid-cols-3 gap-2">
          <button onClick={() => sendAction("accept")} className="inline-flex items-center justify-center gap-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 py-2 text-xs font-medium text-white">
            <Check className="w-3.5 h-3.5" /> Accept
          </button>
          <button onClick={() => sendAction("reached")} className="inline-flex items-center justify-center gap-1 rounded-lg bg-sky-600 hover:bg-sky-500 py-2 text-xs font-medium text-white">
            <MapPin className="w-3.5 h-3.5" /> Reached
          </button>
          <button onClick={() => sendAction("decline")} className="inline-flex items-center justify-center gap-1 rounded-lg bg-slate-800 hover:bg-slate-700 py-2 text-xs font-medium text-slate-200">
            <XCircle className="w-3.5 h-3.5" /> Decline
          </button>
        </div>
        {feedback && <p className="text-xs text-emerald-300">{feedback}</p>}
      </div>
    </div>
  );
}
