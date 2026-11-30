import { useState, type FormEvent } from 'react';
import { LocateFixed, Plus, Save, Sliders } from 'lucide-react';
import type { Zone, ZoneType } from '../contracts/types';

export interface ZoneSettingsPanelProps {
  zones: Zone[];
  canEdit: boolean;
  onCreateZone: (payload: {
    code: string;
    name: string;
    zone_type: ZoneType;
    capacity: number;
    area_m2: number;
    polygon: [number, number][];
  }) => Promise<void>;
  onUpdateZone: (
    zoneId: string,
    payload: {
      name?: string;
      zone_type?: ZoneType;
      capacity?: number;
      area_m2?: number;
    },
  ) => Promise<void>;
}

const ZONE_TYPES: ZoneType[] = [
  'general',
  'entry',
  'exit',
  'restricted',
  'danger',
  'water_edge',
  'medical',
];

export function ZoneSettingsPanel({
  zones,
  canEdit,
  onCreateZone,
  onUpdateZone,
}: ZoneSettingsPanelProps) {
  const [drafts, setDrafts] = useState<
    Record<string, { name: string; capacity: string; area_m2: string; zone_type: ZoneType }>
  >({});
  const [savingId, setSavingId] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // New zone form
  const [showNew, setShowNew] = useState(false);
  const [newCode, setNewCode] = useState('');
  const [newName, setNewName] = useState('');
  const [newType, setNewType] = useState<ZoneType>('general');
  const [newCapacity, setNewCapacity] = useState('250');
  const [newArea, setNewArea] = useState('120');
  const [newLat, setNewLat] = useState('12.9712');
  const [newLon, setNewLon] = useState('77.5942');
  const [creating, setCreating] = useState(false);

  const getDraft = (z: Zone) =>
    drafts[z.zone_id] ?? {
      name: z.name,
      capacity: String(z.capacity),
      area_m2: String(z.area_sqm ?? 0),
      zone_type: z.zone_type,
    };

  const setDraftField = (
    z: Zone,
    field: 'name' | 'capacity' | 'area_m2' | 'zone_type',
    value: string,
  ) => {
    const current = getDraft(z);
    setDrafts((prev) => ({
      ...prev,
      [z.zone_id]: { ...current, [field]: value },
    }));
  };

  const handleSave = async (z: Zone) => {
    const d = getDraft(z);
    const cap = Number(d.capacity);
    const area = Number(d.area_m2);
    if (!Number.isFinite(cap) || cap < 0 || !Number.isFinite(area) || area <= 0) {
      setErrorMsg('Capacity must be >= 0 and area must be > 0.');
      return;
    }
    setSavingId(z.zone_id);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await onUpdateZone(z.zone_id, {
        name: d.name.trim() || z.name,
        capacity: Math.round(cap),
        area_m2: area,
        zone_type: d.zone_type,
      });
      setStatusMsg(`Updated "${d.name.trim() || z.name}" (max capacity: ${Math.round(cap)}).`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to update zone.');
    } finally {
      setSavingId(null);
    }
  };

  const handleUseMyLocation = () => {
    if (!('geolocation' in navigator)) return;
    navigator.geolocation.getCurrentPosition((pos) => {
      setNewLat(pos.coords.latitude.toFixed(6));
      setNewLon(pos.coords.longitude.toFixed(6));
    });
  };

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!newCode.trim() || !newName.trim()) return;
    const lat = Number(newLat);
    const lon = Number(newLon);
    const delta = 0.00035;
    const polygon: [number, number][] =
      Number.isFinite(lat) && Number.isFinite(lon)
        ? [
            [lon - delta, lat - delta],
            [lon + delta, lat - delta],
            [lon + delta, lat + delta],
            [lon - delta, lat + delta],
          ]
        : [];
    setCreating(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await onCreateZone({
        code: newCode.trim(),
        name: newName.trim(),
        zone_type: newType,
        capacity: Math.max(0, Math.round(Number(newCapacity) || 0)),
        area_m2: Math.max(1, Number(newArea) || 100),
        polygon,
      });
      setNewCode('');
      setNewName('');
      setShowNew(false);
      setStatusMsg(`Zone "${newName.trim()}" created.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to create zone.');
    } finally {
      setCreating(false);
    }
  };

  return (
    <section className="aegis-panel" aria-label="Zone Capacity and Settings">
      <div className="aegis-panel-header">
        <h2 className="aegis-panel-title">
          <Sliders size={16} color="var(--accent-primary)" />
          <span>Zone Capacity &amp; Venue Controls ({zones.length})</span>
        </h2>

        {canEdit && (
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => setShowNew((v) => !v)}
          >
            <Plus size={14} />
            <span>{showNew ? 'Cancel' : 'Add Zone'}</span>
          </button>
        )}
      </div>

      {statusMsg && (
        <div
          style={{
            margin: '10px 14px 0',
            padding: '8px 12px',
            borderRadius: 'var(--radius-sm)',
            background: 'rgba(16, 185, 129, 0.14)',
            border: '1px solid rgba(16, 185, 129, 0.35)',
            color: '#6EE7B7',
            fontSize: 12,
          }}
        >
          {statusMsg}
        </div>
      )}

      {errorMsg && (
        <div
          style={{
            margin: '10px 14px 0',
            padding: '8px 12px',
            borderRadius: 'var(--radius-sm)',
            background: 'rgba(239, 68, 68, 0.14)',
            border: '1px solid rgba(239, 68, 68, 0.35)',
            color: '#FCA5A5',
            fontSize: 12,
          }}
        >
          {errorMsg}
        </div>
      )}

      {showNew && canEdit && (
        <form
          onSubmit={handleCreate}
          style={{
            padding: 14,
            borderBottom: '1px solid var(--border-subtle)',
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))',
            gap: 10,
            background: 'rgba(11, 17, 23, 0.5)',
          }}
        >
          <input
            className="input"
            placeholder="Code (e.g. GATE-A)"
            value={newCode}
            onChange={(e) => setNewCode(e.target.value)}
            required
          />
          <input
            className="input"
            placeholder="Zone Name"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            required
          />
          <select
            className="select"
            value={newType}
            onChange={(e) => setNewType(e.target.value as ZoneType)}
          >
            {ZONE_TYPES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
          <input
            className="input"
            type="number"
            min={0}
            placeholder="Max Capacity"
            value={newCapacity}
            onChange={(e) => setNewCapacity(e.target.value)}
            required
          />
          <input
            className="input"
            type="number"
            min={1}
            step="0.1"
            placeholder="Area (m²)"
            value={newArea}
            onChange={(e) => setNewArea(e.target.value)}
            required
          />
          <input
            className="input"
            placeholder="Latitude"
            value={newLat}
            onChange={(e) => setNewLat(e.target.value)}
          />
          <input
            className="input"
            placeholder="Longitude"
            value={newLon}
            onChange={(e) => setNewLon(e.target.value)}
          />
          <div style={{ display: 'flex', gap: 6 }}>
            <button type="button" className="btn btn-ghost btn-sm" onClick={handleUseMyLocation}>
              <LocateFixed size={13} />
              <span>GPS</span>
            </button>
            <button type="submit" className="btn btn-primary btn-sm" disabled={creating}>
              {creating ? 'Creating…' : 'Create Zone'}
            </button>
          </div>
        </form>
      )}

      <div style={{ padding: 14, overflowX: 'auto' }}>
        {zones.length === 0 ? (
          <div style={{ fontSize: 13, color: 'var(--text-muted)' }}>
            No zones configured yet. Click <strong>Add Zone</strong> to create one.
          </div>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
            <thead>
              <tr style={{ textAlign: 'left', color: 'var(--text-muted)', borderBottom: '1px solid var(--border-subtle)' }}>
                <th style={{ padding: '8px 6px' }}>Zone Name</th>
                <th style={{ padding: '8px 6px' }}>Type</th>
                <th style={{ padding: '8px 6px' }}>Current</th>
                <th style={{ padding: '8px 6px' }}>Max Capacity</th>
                <th style={{ padding: '8px 6px' }}>Area (m²)</th>
                <th style={{ padding: '8px 6px' }}>Alert</th>
                {canEdit && <th style={{ padding: '8px 6px' }}>Action</th>}
              </tr>
            </thead>
            <tbody>
              {zones.map((z) => {
                const d = getDraft(z);
                return (
                  <tr key={z.zone_id} style={{ borderBottom: '1px solid var(--border-subtle)' }}>
                    <td style={{ padding: '8px 6px' }}>
                      <input
                        className="input"
                        value={d.name}
                        disabled={!canEdit}
                        onChange={(e) => setDraftField(z, 'name', e.target.value)}
                        style={{ minWidth: 140 }}
                      />
                    </td>
                    <td style={{ padding: '8px 6px' }}>
                      <select
                        className="select"
                        value={d.zone_type}
                        disabled={!canEdit}
                        onChange={(e) => setDraftField(z, 'zone_type', e.target.value)}
                      >
                        {ZONE_TYPES.map((t) => (
                          <option key={t} value={t}>
                            {t}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td style={{ padding: '8px 6px', fontWeight: 700 }}>{z.current_occupancy}</td>
                    <td style={{ padding: '8px 6px' }}>
                      <input
                        className="input"
                        type="number"
                        min={0}
                        disabled={!canEdit}
                        value={d.capacity}
                        onChange={(e) => setDraftField(z, 'capacity', e.target.value)}
                        style={{ width: 90 }}
                      />
                    </td>
                    <td style={{ padding: '8px 6px' }}>
                      <input
                        className="input"
                        type="number"
                        min={1}
                        step="0.1"
                        disabled={!canEdit}
                        value={d.area_m2}
                        onChange={(e) => setDraftField(z, 'area_m2', e.target.value)}
                        style={{ width: 85 }}
                      />
                    </td>
                    <td style={{ padding: '8px 6px' }}>
                      <span className={`badge badge-${z.alert_level}`}>{z.alert_level}</span>
                    </td>
                    {canEdit && (
                      <td style={{ padding: '8px 6px' }}>
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          disabled={savingId === z.zone_id}
                          onClick={() => handleSave(z)}
                        >
                          <Save size={13} />
                          <span>{savingId === z.zone_id ? 'Saving…' : 'Save'}</span>
                        </button>
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </section>
  );
}
