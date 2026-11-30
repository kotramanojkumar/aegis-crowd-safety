import { useState } from 'react';
import { CheckCircle2, ShieldAlert, UserPlus } from 'lucide-react';
import type { Incident, Responder } from '../contracts/types';

export interface IncidentPanelProps {
  incidents: Incident[];
  responders: Responder[];
  onAcknowledge: (incidentId: string) => Promise<void>;
  onAssign: (incidentId: string, responderId: string) => Promise<void>;
  onResolve: (incidentId: string) => Promise<void>;
}

export function IncidentPanel({
  incidents,
  responders,
  onAcknowledge,
  onAssign,
  onResolve,
}: IncidentPanelProps) {
  const [selectedResponders, setSelectedResponders] = useState<Record<string, string>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const runAction = async (incidentId: string, fn: () => Promise<void>) => {
    setBusyId(incidentId);
    setErrorMsg(null);
    try {
      await fn();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Incident action failed');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <section className="aegis-panel" aria-label="Incident Management">
      <div className="aegis-panel-header">
        <h2 className="aegis-panel-title">
          <ShieldAlert size={16} color="var(--status-warning)" />
          <span>Incident Lifecycle ({incidents.length})</span>
        </h2>
        <span className="mono" style={{ fontSize: 11, color: 'var(--text-muted)' }}>
          FSM: Created → Notified → Acknowledged → Assigned → Resolved
        </span>
      </div>

      <div className="aegis-panel-body" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        {errorMsg && (
          <div
            role="alert"
            style={{
              padding: '8px 12px',
              borderRadius: 'var(--radius-sm)',
              backgroundColor: 'var(--status-critical-bg)',
              border: '1px solid var(--status-critical-border)',
              color: '#FCA5A5',
              fontSize: 12,
            }}
          >
            {errorMsg}
          </div>
        )}

        {incidents.length === 0 ? (
          <div className="empty-state">
            <CheckCircle2 size={26} color="var(--status-normal)" />
            <div style={{ fontWeight: 600, color: 'var(--text-primary)' }}>
              No Active Incidents
            </div>
            <div style={{ fontSize: 12 }}>
              Threshold breaches and operator alerts will appear here in real time.
            </div>
          </div>
        ) : (
          <div className="aegis-table-wrap">
            <table className="aegis-table">
              <thead>
                <tr>
                  <th>Incident</th>
                  <th>Zone</th>
                  <th>Severity</th>
                  <th>Status</th>
                  <th>Origin</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {incidents.map((inc) => {
                  const isBusy = busyId === inc.incident_id;
                  const canAck = inc.status === 'Created' || inc.status === 'Notified';
                  const canAssign = inc.status !== 'Resolved';
                  const canResolve = inc.status !== 'Resolved';
                  const chosenResponder =
                    selectedResponders[inc.incident_id] ??
                    inc.assigned_responder_id ??
                    responders[0]?.responder_id ??
                    '';

                  return (
                    <tr key={inc.incident_id}>
                      <td>
                        <div style={{ fontWeight: 600 }}>{inc.title}</div>
                        <div className="mono" style={{ fontSize: 10, color: 'var(--text-muted)' }}>
                          {inc.incident_id} · {new Date(inc.created_at).toLocaleTimeString()}
                        </div>
                      </td>
                      <td>{inc.zone_name || inc.zone_id}</td>
                      <td>
                        <span
                          className={`badge ${
                            inc.severity === 'critical' ? 'badge-critical' : 'badge-warning'
                          }`}
                        >
                          {inc.severity}
                        </span>
                      </td>
                      <td>
                        <span
                          className={`badge ${
                            inc.status === 'Resolved'
                              ? 'badge-normal'
                              : inc.status === 'Assigned' || inc.status === 'Acknowledged'
                                ? 'badge-real'
                                : 'badge-warning'
                          }`}
                        >
                          {inc.status}
                        </span>
                      </td>
                      <td>
                        {inc.is_simulated ? (
                          <span className="badge badge-simulated">SIMULATED</span>
                        ) : (
                          <span className="badge badge-real">REAL</span>
                        )}
                      </td>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                          {canAck && (
                            <button
                              type="button"
                              className="btn btn-sm"
                              disabled={isBusy}
                              onClick={() =>
                                runAction(inc.incident_id, () =>
                                  onAcknowledge(inc.incident_id),
                                )
                              }
                            >
                              Acknowledge
                            </button>
                          )}

                          {canAssign && responders.length > 0 && (
                            <div style={{ display: 'inline-flex', gap: 4 }}>
                              <select
                                className="select"
                                style={{ padding: '4px 6px', fontSize: 11 }}
                                value={chosenResponder}
                                aria-label={`Select responder for ${inc.title}`}
                                onChange={(e) =>
                                  setSelectedResponders((prev) => ({
                                    ...prev,
                                    [inc.incident_id]: e.target.value,
                                  }))
                                }
                              >
                                {responders.map((r) => (
                                  <option key={r.responder_id} value={r.responder_id}>
                                    {r.name} ({r.status})
                                  </option>
                                ))}
                              </select>
                              <button
                                type="button"
                                className="btn btn-sm"
                                disabled={isBusy || !chosenResponder}
                                onClick={() =>
                                  runAction(inc.incident_id, () =>
                                    onAssign(inc.incident_id, chosenResponder),
                                  )
                                }
                              >
                                <UserPlus size={12} />
                                <span>Assign</span>
                              </button>
                            </div>
                          )}

                          {canResolve && (
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              disabled={isBusy}
                              onClick={() =>
                                runAction(inc.incident_id, () =>
                                  onResolve(inc.incident_id),
                                )
                              }
                            >
                              Resolve
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
