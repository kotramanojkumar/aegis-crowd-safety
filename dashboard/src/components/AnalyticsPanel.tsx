import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { BarChart3, Download } from 'lucide-react';
import type { AlertLevel, AnalyticsSummary, Zone } from '../contracts/types';

export interface AnalyticsPanelProps {
  analytics: AnalyticsSummary | null;
  zones: Zone[];
}

const ALERT_HEX: Record<AlertLevel, string> = {
  normal: '#10B981',
  warning: '#F59E0B',
  critical: '#EF4444',
};

function triggerDownload(filename: string, content: string, mimeType: string) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export function AnalyticsPanel({ analytics, zones }: AnalyticsPanelProps) {
  const timeseries = analytics?.timeseries ?? [];
  const zoneBars =
    analytics?.zone_breakdown && analytics.zone_breakdown.length > 0
      ? analytics.zone_breakdown
      : zones.map((z) => ({
          zone_id: z.zone_id,
          name: z.name,
          occupancy: z.current_occupancy,
          capacity: z.capacity,
          density_p_m2: z.density_p_m2,
          alert_level: z.alert_level,
          is_simulated: z.is_simulated,
        }));

  const hasSimulated =
    zoneBars.some((z) => z.is_simulated) || timeseries.some((p) => p.is_simulated);

  const exportJson = () => {
    const payload = {
      exported_at: new Date().toISOString(),
      is_simulated: hasSimulated,
      analytics,
      zones,
    };
    triggerDownload(
      `aegis-crowd-report-${Date.now()}.json`,
      JSON.stringify(payload, null, 2),
      'application/json',
    );
  };

  const exportCsv = () => {
    const header = 'zone_id,name,occupancy,capacity,density_p_m2,alert_level,is_simulated';
    const rows = zoneBars.map((z) =>
      [
        JSON.stringify(z.zone_id),
        JSON.stringify(z.name),
        z.occupancy ?? 0,
        z.capacity ?? 0,
        (z.density_p_m2 ?? 0).toFixed(3),
        z.alert_level,
        z.is_simulated,
      ].join(','),
    );
    triggerDownload(
      `aegis-zone-report-${Date.now()}.csv`,
      [header, ...rows].join('\n'),
      'text/csv;charset=utf-8',
    );
  };

  return (
    <section className="aegis-panel" aria-label="Crowd Analytics">
      <div className="aegis-panel-header">
        <h2 className="aegis-panel-title">
          <BarChart3 size={16} color="var(--accent-primary)" />
          <span>Occupancy &amp; Density Analytics</span>
          {hasSimulated && <span className="badge badge-simulated">SIMULATED</span>}
        </h2>

        <div style={{ display: 'flex', gap: 6 }}>
          <button
            type="button"
            className="btn btn-sm"
            onClick={exportJson}
            disabled={zoneBars.length === 0 && timeseries.length === 0}
          >
            <Download size={12} />
            <span>JSON</span>
          </button>
          <button
            type="button"
            className="btn btn-sm"
            onClick={exportCsv}
            disabled={zoneBars.length === 0}
          >
            <Download size={12} />
            <span>CSV</span>
          </button>
        </div>
      </div>

      <div className="aegis-panel-body" style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
        {timeseries.length === 0 && zoneBars.length === 0 ? (
          <div className="empty-state">
            <BarChart3 size={26} color="var(--text-muted)" />
            <div style={{ fontWeight: 600, color: 'var(--text-primary)' }}>
              No Telemetry Analytics Yet
            </div>
            <div style={{ fontSize: 12 }}>
              Charts populate automatically as edge cameras stream counts or when the{' '}
              <strong>SIMULATED</strong> scenario is loaded.
            </div>
          </div>
        ) : (
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))',
              gap: 16,
            }}
          >
            <div>
              <div
                style={{
                  fontSize: 11,
                  fontWeight: 600,
                  textTransform: 'uppercase',
                  color: 'var(--text-secondary)',
                  marginBottom: 8,
                }}
              >
                Occupancy &amp; Density Trend
              </div>
              {timeseries.length === 0 ? (
                <div
                  style={{
                    height: 220,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    border: '1px dashed var(--border-subtle)',
                    borderRadius: 'var(--radius-sm)',
                    fontSize: 12,
                    color: 'var(--text-muted)',
                  }}
                >
                  Awaiting timeseries samples...
                </div>
              ) : (
                <div style={{ width: '100%', height: 220 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart
                      data={timeseries.map((p) => ({
                        ...p,
                        timeLabel: new Date(p.ts).toLocaleTimeString([], {
                          hour: '2-digit',
                          minute: '2-digit',
                          second: '2-digit',
                        }),
                      }))}
                    >
                      <defs>
                        <linearGradient id="occGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#38BDF8" stopOpacity={0.35} />
                          <stop offset="95%" stopColor="#38BDF8" stopOpacity={0.0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                      <XAxis
                        dataKey="timeLabel"
                        stroke="#6B7C93"
                        tick={{ fontSize: 10 }}
                      />
                      <YAxis stroke="#6B7C93" tick={{ fontSize: 10 }} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#121A24',
                          border: '1px solid rgba(148,163,184,0.25)',
                          borderRadius: 6,
                          fontSize: 12,
                          color: '#E6EDF3',
                        }}
                      />
                      <Area
                        type="monotone"
                        dataKey="total_occupancy"
                        name="Occupancy"
                        stroke="#38BDF8"
                        fillOpacity={1}
                        fill="url(#occGrad)"
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div>
              <div
                style={{
                  fontSize: 11,
                  fontWeight: 600,
                  textTransform: 'uppercase',
                  color: 'var(--text-secondary)',
                  marginBottom: 8,
                }}
              >
                Zone Occupancy vs Capacity
              </div>
              {zoneBars.length === 0 ? (
                <div
                  style={{
                    height: 220,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    border: '1px dashed var(--border-subtle)',
                    borderRadius: 'var(--radius-sm)',
                    fontSize: 12,
                    color: 'var(--text-muted)',
                  }}
                >
                  No zones configured
                </div>
              ) : (
                <div style={{ width: '100%', height: 220 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={zoneBars}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                      <XAxis dataKey="name" stroke="#6B7C93" tick={{ fontSize: 10 }} />
                      <YAxis stroke="#6B7C93" tick={{ fontSize: 10 }} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#121A24',
                          border: '1px solid rgba(148,163,184,0.25)',
                          borderRadius: 6,
                          fontSize: 12,
                          color: '#E6EDF3',
                        }}
                      />
                      <Bar dataKey="occupancy" name="Occupancy" radius={[4, 4, 0, 0]}>
                        {zoneBars.map((entry, idx) => (
                          <Cell
                            key={entry.zone_id ?? `${entry.name}-${idx}`}
                            fill={ALERT_HEX[entry.alert_level] ?? '#10B981'}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
