import { useEffect, useState, type FormEvent } from 'react';
import { CheckCircle2, Crosshair, Plus, Trash2, X } from 'lucide-react';
import {
  apiClient,
  type CalibrationPoint,
  type CameraCalibrationResponse,
} from '../api/client';
import type { Camera } from '../contracts/types';

export interface CalibrationModalProps {
  camera: Camera;
  onClose: () => void;
  onCalibrate?: (
    cameraId: string,
    points: CalibrationPoint[],
  ) => Promise<CameraCalibrationResponse>;
}

interface PointDraft {
  image_x: string;
  image_y: string;
  ground_x_m: string;
  ground_y_m: string;
}

const DEFAULT_POINTS: PointDraft[] = [
  { image_x: '120', image_y: '180', ground_x_m: '0.0', ground_y_m: '0.0' },
  { image_x: '1160', image_y: '180', ground_x_m: '12.0', ground_y_m: '0.0' },
  { image_x: '1180', image_y: '680', ground_x_m: '12.0', ground_y_m: '8.0' },
  { image_x: '100', image_y: '680', ground_x_m: '0.0', ground_y_m: '8.0' },
];

export function CalibrationModal({
  camera,
  onClose,
  onCalibrate,
}: CalibrationModalProps) {
  const [rows, setRows] = useState<PointDraft[]>(() =>
    DEFAULT_POINTS.map((p) => ({ ...p })),
  );
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [result, setResult] = useState<CameraCalibrationResponse | null>(null);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !saving) {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onClose, saving]);

  const updateCell = (idx: number, field: keyof PointDraft, value: string) => {
    setRows((prev) =>
      prev.map((row, i) => (i === idx ? { ...row, [field]: value } : row)),
    );
  };

  const addRow = () => {
    setRows((prev) => [
      ...prev,
      { image_x: '', image_y: '', ground_x_m: '', ground_y_m: '' },
    ]);
  };

  const removeRow = (idx: number) => {
    if (rows.length <= 4) return;
    setRows((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setResult(null);

    if (rows.length < 4) {
      setErrorMsg('At least 4 calibration point correspondences are required.');
      return;
    }

    const parsed: CalibrationPoint[] = [];
    for (let i = 0; i < rows.length; i += 1) {
      const r = rows[i];
      if (!r) continue;
      const image_x = Number(r.image_x);
      const image_y = Number(r.image_y);
      const ground_x_m = Number(r.ground_x_m);
      const ground_y_m = Number(r.ground_y_m);

      if (
        !Number.isFinite(image_x) ||
        !Number.isFinite(image_y) ||
        !Number.isFinite(ground_x_m) ||
        !Number.isFinite(ground_y_m) ||
        r.image_x.trim() === '' ||
        r.image_y.trim() === '' ||
        r.ground_x_m.trim() === '' ||
        r.ground_y_m.trim() === ''
      ) {
        setErrorMsg(`Point #${i + 1} must have valid numeric coordinates.`);
        return;
      }
      parsed.push({ image_x, image_y, ground_x_m, ground_y_m });
    }

    setSaving(true);
    try {
      const saveFn =
        onCalibrate ??
        ((id: string, pts: CalibrationPoint[]) =>
          apiClient.calibrateCamera(id, pts));
      const res = await saveFn(camera.camera_id, parsed);
      setResult(res);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : 'Failed to save camera calibration',
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="calibration-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget && !saving) onClose();
      }}
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 100,
        backgroundColor: 'rgba(6, 10, 15, 0.78)',
        backdropFilter: 'blur(4px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: 16,
      }}
    >
      <div
        className="aegis-panel"
        style={{
          width: '100%',
          maxWidth: 680,
          maxHeight: '90vh',
          overflowY: 'auto',
          boxShadow: '0 20px 50px rgba(0, 0, 0, 0.6)',
        }}
      >
        <div className="aegis-panel-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Crosshair size={16} color="var(--accent-primary)" />
            <div>
              <h3
                id="calibration-modal-title"
                className="aegis-panel-title"
                style={{ margin: 0 }}
              >
                Homography Calibration — {camera.name}
              </h3>
              <div
                className="mono"
                style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}
              >
                {camera.camera_id} · {camera.zone_id} · Admin / Supervisor only
              </div>
            </div>
          </div>

          <button
            type="button"
            className="btn btn-sm"
            onClick={onClose}
            disabled={saving}
            aria-label="Close calibration modal"
          >
            <X size={14} />
          </button>
        </div>

        <form
          onSubmit={handleSubmit}
          className="aegis-panel-body"
          style={{ display: 'flex', flexDirection: 'column', gap: 12 }}
        >
          <p style={{ margin: 0, fontSize: 12, color: 'var(--text-secondary)' }}>
            Enter at least <strong>4</strong> non-collinear image pixel{' '}
            <span className="mono">(image_x, image_y)</span> to ground-plane
            meter <span className="mono">(ground_x_m, ground_y_m)</span>{' '}
            correspondences to compute the camera-to-ground homography.
          </p>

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

          {result && (
            <div
              role="status"
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 8,
                padding: '8px 12px',
                borderRadius: 'var(--radius-sm)',
                backgroundColor: 'var(--status-normal-bg)',
                border: '1px solid var(--status-normal-border)',
                color: '#6EE7B7',
                fontSize: 12,
              }}
            >
              <CheckCircle2 size={15} />
              <span>
                Calibration saved for <strong>{camera.camera_id}</strong>
                {typeof result.reprojection_error_m === 'number'
                  ? ` (RMSE: ${result.reprojection_error_m.toFixed(3)} m)`
                  : ''}
                .
              </span>
            </div>
          )}

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: '32px 1fr 1fr 1fr 1fr 36px',
              gap: 8,
              alignItems: 'center',
              fontSize: 11,
              color: 'var(--text-muted)',
              fontWeight: 600,
              paddingBottom: 4,
              borderBottom: '1px solid var(--border-subtle)',
            }}
          >
            <span>#</span>
            <span>image_x (px)</span>
            <span>image_y (px)</span>
            <span>ground_x_m (m)</span>
            <span>ground_y_m (m)</span>
            <span />
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {rows.map((row, idx) => (
              <div
                key={idx}
                style={{
                  display: 'grid',
                  gridTemplateColumns: '32px 1fr 1fr 1fr 1fr 36px',
                  gap: 8,
                  alignItems: 'center',
                }}
              >
                <span
                  className="mono"
                  style={{ fontSize: 12, color: 'var(--text-secondary)' }}
                >
                  P{idx + 1}
                </span>
                <input
                  type="number"
                  step="any"
                  className="input mono"
                  value={row.image_x}
                  onChange={(e) => updateCell(idx, 'image_x', e.target.value)}
                  aria-label={`Point ${idx + 1} image_x`}
                  required
                />
                <input
                  type="number"
                  step="any"
                  className="input mono"
                  value={row.image_y}
                  onChange={(e) => updateCell(idx, 'image_y', e.target.value)}
                  aria-label={`Point ${idx + 1} image_y`}
                  required
                />
                <input
                  type="number"
                  step="any"
                  className="input mono"
                  value={row.ground_x_m}
                  onChange={(e) => updateCell(idx, 'ground_x_m', e.target.value)}
                  aria-label={`Point ${idx + 1} ground_x_m`}
                  required
                />
                <input
                  type="number"
                  step="any"
                  className="input mono"
                  value={row.ground_y_m}
                  onChange={(e) => updateCell(idx, 'ground_y_m', e.target.value)}
                  aria-label={`Point ${idx + 1} ground_y_m`}
                  required
                />
                <button
                  type="button"
                  className="btn btn-sm"
                  disabled={rows.length <= 4 || saving}
                  onClick={() => removeRow(idx)}
                  title={
                    rows.length <= 4
                      ? 'Minimum 4 points required'
                      : `Remove point ${idx + 1}`
                  }
                  aria-label={`Remove point ${idx + 1}`}
                >
                  <Trash2 size={12} />
                </button>
              </div>
            ))}
          </div>

          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 10,
              marginTop: 6,
              paddingTop: 10,
              borderTop: '1px solid var(--border-subtle)',
            }}
          >
            <button
              type="button"
              className="btn btn-sm"
              onClick={addRow}
              disabled={saving}
            >
              <Plus size={13} />
              <span>Add Point ({rows.length})</span>
            </button>

            <div style={{ display: 'flex', gap: 8 }}>
              <button
                type="button"
                className="btn btn-sm"
                onClick={onClose}
                disabled={saving}
              >
                Close
              </button>
              <button
                type="submit"
                className="btn btn-primary btn-sm"
                disabled={saving}
              >
                <Crosshair size={13} />
                <span>{saving ? 'Calibrating...' : 'Save Calibration'}</span>
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
