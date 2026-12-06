import { useEffect, useState } from "react";
import { Bell, Check, VolumeX, Volume2, ShieldAlert, Trash2, Plus } from "lucide-react";

interface RuleItem {
  id: string;
  zone_id: string;
  rule_type: string;
  severity: string;
  cooldown_sec: number;
  escalate_after_sec: number;
  muted: boolean;
}

interface AlertItem {
  id: string;
  alert_type: string;
  severity: string;
  status: string;
  explanation: string;
  measured_value: number;
  threshold_value: number;
  snapshot_key: string;
  priority_score?: number;
  priority_band?: string;
  priority_reasons?: string[];
  playbook?: { title: string; steps: string[] };
  created_at: string;
}

interface ZoneOption {
  id: string;
  name: string;
}

export function AlertsPanel({ token, activeVenueId = "" }: { token: string; activeVenueId?: string }) {
  const [rules, setRules] = useState<RuleItem[]>([]);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [zones, setZones] = useState<ZoneOption[]>([]);

  const [zoneId, setZoneId] = useState("");
  const [ruleType, setRuleType] = useState("overcrowding");
  const [severity, setSeverity] = useState("warning");
  const [cooldown, setCooldown] = useState(30);
  const [escalate, setEscalate] = useState(120);
  const [msg, setMsg] = useState<string | null>(null);
  const [selectedAlert, setSelectedAlert] = useState<AlertItem | null>(null);
  const [sortBy, setSortBy] = useState<"priority" | "created_at">("priority");

  const authHeaders = { Authorization: `Bearer ${token}` };

  async function refresh() {
    const params = new URLSearchParams();
    if (activeVenueId) params.set("venue_id", activeVenueId);
    params.set("sort_by", sortBy);
    const aq = `?${params.toString()}`;
    const vq = activeVenueId ? `?venue_id=${encodeURIComponent(activeVenueId)}` : "";
    const [rRes, aRes, zRes] = await Promise.all([
      fetch(`/api/v1/rules${vq}`, { headers: authHeaders }),
      fetch(`/api/v1/alerts${aq}`, { headers: authHeaders }),
      fetch(`/api/v1/zones${vq}`, { headers: authHeaders }),
    ]);
    if (rRes.ok) setRules((await rRes.json()).items || []);
    if (aRes.ok) setAlerts((await aRes.json()).items || []);
    if (zRes.ok) {
      const zList = (await zRes.json()).items || [];
      setZones(zList);
      if (!zoneId && zList.length) setZoneId(zList[0].id);
    }
  }

  useEffect(() => {
    refresh();
    const t = setInterval(() => {
      if (!document.hidden) refresh();
    }, 4000);
    return () => clearInterval(t);
  }, [token, activeVenueId, sortBy]);

  async function createRule(e: React.FormEvent) {
    e.preventDefault();
    if (!zoneId) return setMsg("Create a zone first.");
    const res = await fetch("/api/v1/rules", {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({
        zone_id: zoneId,
        rule_type: ruleType,
        severity,
        cooldown_sec: Number(cooldown),
        escalate_after_sec: Number(escalate),
      }),
    });
    if (res.ok) {
      setMsg("Alert rule created.");
      await refresh();
    }
  }

  async function toggleMute(rule: RuleItem) {
    await fetch(`/api/v1/rules/${rule.id}`, {
      method: "PATCH",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ muted: !rule.muted }),
    });
    await refresh();
  }

  async function deleteRule(id: string) {
    await fetch(`/api/v1/rules/${id}`, { method: "DELETE", headers: authHeaders });
    await refresh();
  }

  async function alertAction(id: string, action: "ack" | "false-alarm" | "convert-incident") {
    const res = await fetch(`/api/v1/alerts/${id}/${action}`, { method: "POST", headers: authHeaders });
    if (res.ok && action === "convert-incident") {
      const data = await res.json();
      setMsg(`Converted to incident ${data.code}`);
    }
    await refresh();
  }

  return (
    <div className="space-y-6">
      <form onSubmit={createRule} className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <Bell className="w-4 h-4 text-rose-400" /> Configure Alert Rule
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-6 gap-2">
          <select value={zoneId} onChange={(e) => setZoneId(e.target.value)} aria-label="Alert Zone" className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white">
            {zones.length === 0 && <option value="">No zones yet</option>}
            {zones.map((z) => <option key={z.id} value={z.id}>{z.name}</option>)}
          </select>
          <select
            value={ruleType}
            onChange={(e) => {
              const next = e.target.value;
              setRuleType(next);
              if (next === "overcrowding") {
                setSeverity("warning");
                setCooldown(30);
                setEscalate(120);
              } else if (next === "intrusion") {
                setSeverity("critical");
                setCooldown(10);
                setEscalate(60);
              } else if (next === "dwell") {
                setSeverity("warning");
                setCooldown(60);
                setEscalate(180);
              } else if (next === "abnormal_motion") {
                setSeverity("critical");
                setCooldown(15);
                setEscalate(60);
              }
            }}
            aria-label="Alert Rule Type"
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white"
          >
            <option value="overcrowding">Overcrowding</option>
            <option value="intrusion">Intrusion</option>
            <option value="dwell">Dwell / Loitering</option>
            <option value="abnormal_motion">Abnormal Motion</option>
          </select>
          <select value={severity} onChange={(e) => setSeverity(e.target.value)} aria-label="Alert Severity" className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white">
            <option value="info">Info</option>
            <option value="warning">Warning</option>
            <option value="critical">Critical</option>
          </select>
          <select value={cooldown} onChange={(e) => setCooldown(Number(e.target.value))} aria-label="Cooldown Seconds" className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white">
            <option value={10}>Cooldown: 10s</option>
            <option value={15}>Cooldown: 15s</option>
            <option value={30}>Cooldown: 30s</option>
            <option value={60}>Cooldown: 60s</option>
            <option value={120}>Cooldown: 120s</option>
            <option value={300}>Cooldown: 300s</option>
          </select>
          <select value={escalate} onChange={(e) => setEscalate(Number(e.target.value))} aria-label="Escalate After Seconds" className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white">
            <option value={30}>Escalate: 30s</option>
            <option value={60}>Escalate: 60s</option>
            <option value={120}>Escalate: 120s</option>
            <option value={180}>Escalate: 180s</option>
            <option value={300}>Escalate: 300s</option>
            <option value={600}>Escalate: 600s</option>
          </select>
          <button type="submit" className="inline-flex items-center justify-center gap-1 rounded-lg bg-rose-600 hover:bg-rose-500 px-3 py-2 text-xs font-medium text-white">
            <Plus className="w-3.5 h-3.5" /> Add Rule
          </button>
        </div>
        {msg && <p className="text-xs text-emerald-300">{msg}</p>}
      </form>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-2">
          <h3 className="text-sm font-semibold text-white mb-2">Active Rules ({rules.length})</h3>
          {rules.map((r) => (
            <div key={r.id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs">
              <div>
                <div className="font-semibold text-white">{r.rule_type} <span className="uppercase text-amber-300">[{r.severity}]</span></div>
                <div className="text-[11px] text-slate-400">Cooldown {r.cooldown_sec}s · Escalate {r.escalate_after_sec}s</div>
              </div>
              <div className="flex items-center gap-2">
                <button onClick={() => toggleMute(r)} title={r.muted ? "Unmute" : "Mute"} className="text-slate-300 hover:text-white">
                  {r.muted ? <VolumeX className="w-4 h-4 text-amber-400" /> : <Volume2 className="w-4 h-4 text-emerald-400" />}
                </button>
                <button onClick={() => deleteRule(r.id)} className="text-rose-400 hover:text-rose-300"><Trash2 className="w-3.5 h-3.5" /></button>
              </div>
            </div>
          ))}
          {rules.length === 0 && <p className="text-xs text-slate-400">No alert rules configured.</p>}
        </div>

        <div className="lg:col-span-2 rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-white">Live Alerts Feed ({alerts.length})</h3>
            <div className="flex items-center gap-2">
              <button
                type="button"
                aria-label="Toggle alert sort order"
                onClick={() => setSortBy((s) => (s === "priority" ? "created_at" : "priority"))}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-800"
              >
                Sort: {sortBy === "priority" ? "Priority" : "Latest"}
              </button>
              {alerts.length > 0 && (
                <button
                  onClick={async () => {
                    const res = await fetch("/api/v1/alerts", { method: "DELETE", headers: authHeaders });
                    if (res.ok) await refresh();
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1 text-xs font-medium text-rose-300 hover:bg-rose-500/20 transition"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  Clear All
                </button>
              )}
            </div>
          </div>
          {alerts.map((a) => (
            <div key={a.id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 flex flex-col md:flex-row gap-3 justify-between">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  {a.priority_band && (
                    <span className={`px-2 py-0.5 rounded font-mono font-bold ${a.priority_band === "P1" ? "bg-rose-600/30 text-rose-200 border border-rose-500/40" : a.priority_band === "P2" ? "bg-amber-600/30 text-amber-200 border border-amber-500/40" : "bg-slate-800 text-slate-300"}`}>
                      {a.priority_band} ({a.priority_score ?? 0})
                    </span>
                  )}
                  <span className={`px-2 py-0.5 rounded-full font-medium uppercase ${a.severity === "critical" ? "bg-rose-500/20 text-rose-300" : "bg-amber-500/20 text-amber-300"}`}>{a.severity}</span>
                  <span className="font-semibold text-white">{a.alert_type}</span>
                  <span className="text-slate-400">· {a.status}</span>
                </div>
                <p className="text-xs text-slate-200">{a.explanation}</p>
                <div className="text-[11px] text-slate-400">Measured: {a.measured_value} vs Threshold: {a.threshold_value}</div>
                {a.priority_reasons && a.priority_reasons.length > 0 && (
                  <div className="text-[10px] font-mono text-slate-400">Priority factors: {a.priority_reasons.join(" · ")}</div>
                )}
                <div className="flex flex-wrap gap-2 pt-1">
                  <button onClick={() => alertAction(a.id, "ack")} className="inline-flex items-center gap-1 rounded bg-emerald-600/20 border border-emerald-500/40 px-2 py-1 text-[11px] text-emerald-300">
                    <Check className="w-3 h-3" /> Acknowledge
                  </button>
                  <button onClick={() => alertAction(a.id, "false-alarm")} className="rounded bg-slate-800 px-2 py-1 text-[11px] text-slate-300">False Alarm</button>
                  <button onClick={() => alertAction(a.id, "convert-incident")} className="inline-flex items-center gap-1 rounded bg-rose-600/20 border border-rose-500/40 px-2 py-1 text-[11px] text-rose-300">
                    <ShieldAlert className="w-3 h-3" /> Convert to Incident
                  </button>
                  {a.playbook && (
                    <button
                      onClick={() => setSelectedAlert(selectedAlert?.id === a.id ? null : a)}
                      className="rounded border border-sky-500/40 bg-sky-500/10 px-2 py-1 text-[11px] text-sky-300"
                    >
                      {selectedAlert?.id === a.id ? "Hide Playbook" : "Response Playbook"}
                    </button>
                  )}
                </div>
                {selectedAlert?.id === a.id && a.playbook && (
                  <div className="mt-2 rounded-lg border border-sky-500/30 bg-sky-950/30 p-3 space-y-1.5">
                    <div className="text-xs font-semibold text-sky-300">{a.playbook.title}</div>
                    <ol className="list-decimal list-inside space-y-1 text-[11px] text-slate-200">
                      {a.playbook.steps.map((st, idx) => (
                        <li key={idx}>{st}</li>
                      ))}
                    </ol>
                  </div>
                )}
              </div>
              <span className="text-[10px] font-mono-data text-slate-400 border border-slate-800 rounded px-2 py-0.5 shrink-0 self-start">
                Metadata only · Zero-media privacy
              </span>
            </div>
          ))}
          {alerts.length === 0 && <p className="text-xs text-slate-400">No alerts fired yet.</p>}
        </div>
      </div>
    </div>
  );
}
