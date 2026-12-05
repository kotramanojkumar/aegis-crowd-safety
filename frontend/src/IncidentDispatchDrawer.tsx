import { useEffect, useState } from "react";
import { Users, Send, RefreshCw } from "lucide-react";

interface Recommendation {
  responder: { id: string; name: string; team: string; availability_status: string };
  suitability_score: number;
  reasons: string[];
}

interface DispatchRow {
  id: string;
  responder_name: string;
  responder_team: string;
  responsibility: string;
  status: string;
}

export function IncidentDispatchDrawer({ token, incidentId }: { token: string; incidentId: string }) {
  const [dispatches, setDispatches] = useState<DispatchRow[]>([]);
  const [recs, setRecs] = useState<Recommendation[]>([]);
  const [errorMsg, setErrorMsg] = useState("");
  const authHeaders = { Authorization: `Bearer ${token}` };

  async function loadDispatches() {
    const res = await fetch(`/api/v1/dispatches?incident_id=${encodeURIComponent(incidentId)}`, { headers: authHeaders });
    if (res.ok) setDispatches((await res.json()).items || []);
  }

  useEffect(() => {
    setRecs([]);
    setErrorMsg("");
    loadDispatches();
  }, [incidentId, token]);

  async function recommend() {
    setErrorMsg("");
    const res = await fetch(`/api/v1/incidents/${incidentId}/responder-recommendations`, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    if (res.ok) setRecs((await res.json()).recommendations || []);
  }

  async function dispatchResponder(rec: Recommendation) {
    setErrorMsg("");
    const res = await fetch("/api/v1/dispatches", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({
        incident_id: incidentId,
        responder_id: rec.responder.id,
        responsibility: "Incident Response",
        initial_status: "dispatched",
        suitability_score: rec.suitability_score,
        recommendation_reasons: rec.reasons,
      }),
    });
    if (res.ok) {
      await loadDispatches();
    } else {
      const err = await res.json().catch(() => ({ detail: "Dispatch failed" }));
      setErrorMsg(err.detail || "Dispatch failed");
    }
  }

  return (
    <div className="border-t border-slate-800 pt-4 space-y-3">
      <div className="flex items-center justify-between">
        <div className="text-xs font-semibold text-slate-200 flex items-center gap-2">
          <Users className="w-4 h-4 text-sky-400" /> Responder Dispatch ({dispatches.length})
        </div>
        <button
          onClick={recommend}
          className="inline-flex items-center gap-1 rounded bg-sky-600/20 border border-sky-500/40 px-2.5 py-1 text-[11px] text-sky-300 hover:bg-sky-600/30"
        >
          <RefreshCw className="w-3 h-3" /> Recommend Responders
        </button>
      </div>

      {errorMsg && <div className="text-xs text-rose-300">{errorMsg}</div>}

      {dispatches.length > 0 && (
        <div className="space-y-1.5">
          {dispatches.map((d) => (
            <div key={d.id} className="text-xs bg-slate-950/60 rounded px-3 py-1.5 flex items-center justify-between">
              <span className="text-slate-200">
                <strong>{d.responder_name}</strong> ({d.responder_team}) — {d.responsibility}
              </span>
              <span className="uppercase text-amber-300 text-[11px]">{d.status.replace("_", " ")}</span>
            </div>
          ))}
        </div>
      )}

      {recs.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          {recs.slice(0, 4).map((r) => (
            <div key={r.responder.id} className="rounded border border-slate-800 bg-slate-950/70 p-2.5 text-xs space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-medium text-white">{r.responder.name} ({r.responder.team})</span>
                <span className="text-emerald-300 font-semibold">{r.suitability_score}%</span>
              </div>
              <button
                onClick={() => dispatchResponder(r)}
                className="inline-flex items-center gap-1 rounded bg-emerald-600 hover:bg-emerald-500 px-2 py-1 text-[11px] text-white"
              >
                <Send className="w-3 h-3" /> Authorize & Dispatch
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
