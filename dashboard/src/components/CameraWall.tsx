import { useState, type FormEvent } from 'react';
import QRCode from 'qrcode';
import {
  Camera as CameraIcon,
  Crosshair,
  Plus,
  QrCode,
  RefreshCw,
  Smartphone,
  Trash2,
  Video,
  WifiOff,
  X,
} from 'lucide-react';
import { apiClient } from '../api/client';
import { CalibrationModal } from './CalibrationModal';
import type {
  Camera,
  CameraRegisterRequest,
  SourceType,
  Zone,
} from '../contracts/types';

export interface CameraWallProps {
  cameras: Camera[];
  zones: Zone[];
  onRegisterCamera: (payload: CameraRegisterRequest) => Promise<void>;
  onRemoveCamera: (cameraId: string) => Promise<void>;
  onReconnectCamera: (cameraId: string) => Promise<void>;
}

type GridLayout = 1 | 4 | 9 | 16;

export function CameraWall({
  cameras,
  zones,
  onRegisterCamera,
  onRemoveCamera,
  onReconnectCamera,
}: CameraWallProps) {
  const [layout, setLayout] = useState<GridLayout>(4);
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState('');
  const [sourceType, setSourceType] = useState<SourceType>('RTSP');
  const [zoneId, setZoneId] = useState('');
  const [sourceUri, setSourceUri] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [calibratingCamera, setCalibratingCamera] = useState<Camera | null>(null);
  const [usbIndex, setUsbIndex] = useState('0');
  const [usbTesting, setUsbTesting] = useState(false);
  const [usbTestMsg, setUsbTestMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const [pairModalOpen, setPairModalOpen] = useState(false);
  const [pairLoading, setPairLoading] = useState(false);
  const [pairInfo, setPairInfo] = useState<{
    camera_id: string;
    pairing_url: string;
    expires_in_seconds: number;
    qrDataUrl: string;
  } | null>(null);

  const visibleCameras = cameras.slice(0, layout);

  const handleTestWebcam = async () => {
    const idx = Math.max(0, Math.min(16, Number.parseInt(usbIndex, 10) || 0));
    setUsbTesting(true);
    setUsbTestMsg(null);
    try {
      const res = await apiClient.testWebcam(idx);
      setUsbTestMsg({ ok: res.available, text: res.message });
      if (res.available && !sourceUri.trim()) {
        setSourceUri(`usb://${idx}`);
      }
    } catch (err) {
      setUsbTestMsg({
        ok: false,
        text: err instanceof Error ? err.message : 'Webcam test failed.',
      });
    } finally {
      setUsbTesting(false);
    }
  };

  const handleConnectPhone = async () => {
    setPairModalOpen(true);
    setPairLoading(true);
    setErrorMsg(null);
    try {
      const targetZoneId = zoneId.trim() || zones[0]?.zone_id || 'zone-unassigned';
      const cam = await apiClient.registerCamera({
        name: `Phone Cam ${cameras.filter((c) => c.source_type === 'PHONE').length + 1}`,
        source_type: 'PHONE',
        zone_id: targetZoneId,
        source_uri: 'phone://qr-pending',
        is_simulated: false,
      });
      const qrRes = await apiClient.createPairingQr({ camera_id: cam.camera_id });
      const qrDataUrl = await QRCode.toDataURL(qrRes.pairing_url, {
        width: 240,
        margin: 2,
      });
      setPairInfo({
        camera_id: qrRes.camera_id,
        pairing_url: qrRes.pairing_url,
        expires_in_seconds: qrRes.expires_in_seconds,
        qrDataUrl,
      });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to generate phone QR.');
      setPairModalOpen(false);
    } finally {
      setPairLoading(false);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setSubmitting(true);
    setErrorMsg(null);
    try {
      const targetZoneId = zoneId.trim() || zones[0]?.zone_id || 'zone-unassigned';
      await onRegisterCamera({
        name: name.trim(),
        source_type: sourceType,
        zone_id: targetZoneId,
        source_uri: sourceUri.trim() || undefined,
        is_simulated: sourceType === 'SIMULATED',
      });
      setName('');
      setSourceUri('');
      setShowForm(false);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to register camera');
    } finally {
      setSubmitting(false);
    }
  };

  const handleAction = async (cameraId: string, fn: () => Promise<void>) => {
    setBusyId(cameraId);
    setErrorMsg(null);
    try {
      await fn();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Camera action failed');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <section className="aegis-panel" aria-label="Camera Wall">
      <div className="aegis-panel-header">
        <h2 className="aegis-panel-title">
          <Video size={16} color="var(--accent-primary)" />
          <span>Camera Wall ({cameras.length})</span>
        </h2>

        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <div className="tab-bar" role="group" aria-label="Camera grid layout">
            {([1, 4, 9, 16] as const).map((count) => (
              <button
                key={count}
                type="button"
                className={`tab-btn ${layout === count ? 'active' : ''}`}
                onClick={() => setLayout(count)}
              >
                {count}x
              </button>
            ))}
          </div>

          <button
            type="button"
            className="btn btn-sm"
            onClick={handleConnectPhone}
          >
            <QrCode size={14} />
            <span>Connect Phone</span>
          </button>

          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => setShowForm((prev) => !prev)}
          >
            <Plus size={14} />
            <span>Register Camera</span>
          </button>
        </div>
      </div>

      <div className="aegis-panel-body" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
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

        {showForm && (
          <form
            onSubmit={handleSubmit}
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))',
              gap: 8,
              padding: 12,
              borderRadius: 'var(--radius-sm)',
              backgroundColor: 'var(--bg-surface-elevated)',
              border: '1px solid var(--border-subtle)',
            }}
          >
            <input
              className="input"
              placeholder="Camera Name (e.g. Gate A)"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
            <select
              className="select"
              value={sourceType}
              onChange={(e) => setSourceType(e.target.value as SourceType)}
              aria-label="Source Type"
            >
              <option value="RTSP">RTSP</option>
              <option value="USB">USB</option>
              <option value="PHONE">PHONE</option>
              <option value="SIMULATED">SIMULATED</option>
            </select>
            <select
              className="select"
              value={zoneId}
              onChange={(e) => setZoneId(e.target.value)}
              aria-label="Zone"
            >
              <option value="">
                {zones.length > 0 ? 'Select Zone...' : 'Default Zone'}
              </option>
              {zones.map((z) => (
                <option key={z.zone_id} value={z.zone_id}>
                  {z.name}
                </option>
              ))}
            </select>
            <input
              className="input"
              placeholder={
                sourceType === 'RTSP'
                  ? 'rtsp://user:pass@host:554/stream'
                  : sourceType === 'USB'
                    ? 'usb://0'
                    : 'Source URI / Device ID (optional)'
              }
              value={sourceUri}
              onChange={(e) => setSourceUri(e.target.value)}
            />
            {sourceType === 'USB' && (
              <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                <input
                  className="input"
                  type="number"
                  min={0}
                  max={16}
                  value={usbIndex}
                  onChange={(e) => setUsbIndex(e.target.value)}
                  aria-label="USB Device Index"
                  style={{ width: 72 }}
                />
                <button
                  type="button"
                  className="btn btn-sm"
                  disabled={usbTesting}
                  onClick={handleTestWebcam}
                >
                  {usbTesting ? 'Testing…' : 'Test Device Index'}
                </button>
              </div>
            )}
            <div style={{ display: 'flex', gap: 6 }}>
              <button type="submit" className="btn btn-primary btn-sm" disabled={submitting}>
                {submitting ? 'Saving...' : 'Add'}
              </button>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => setShowForm(false)}
              >
                Cancel
              </button>
            </div>
            {(sourceType === 'USB' || sourceType === 'RTSP') && (
              <div style={{ gridColumn: '1 / -1', fontSize: 11, color: 'var(--text-muted)' }}>
                {sourceType === 'USB'
                  ? usbTestMsg
                    ? <span style={{ color: usbTestMsg.ok ? '#6EE7B7' : '#FCD34D' }}>{usbTestMsg.text}</span>
                    : 'Run Aegis directly on Windows when using a Windows webcam; Docker Desktop does not pass host webcams into containers.'
                  : 'IP/CCTV: Register an RTSP/RTSPS source. Credentials stay on the Aegis server.'}
              </div>
            )}
          </form>
        )}

        {cameras.length === 0 ? (
          <div className="empty-state">
            <CameraIcon size={28} color="var(--text-muted)" />
            <div style={{ fontWeight: 600, color: 'var(--text-primary)' }}>
              No Cameras Connected
            </div>
            <div style={{ fontSize: 12, maxWidth: 420 }}>
              Register a real USB, Phone QR, or RTSP camera feed above, or load the{' '}
              <strong>SIMULATED</strong> bathing-ghat scenario from the top bar.
            </div>
          </div>
        ) : (
          <div className={`camera-grid-${layout}`}>
            {visibleCameras.map((cam) => {
              const isSim = cam.is_simulated || cam.source_type === 'SIMULATED';
              const isErr = cam.status === 'error' || cam.status === 'disconnected';
              const isBusy = busyId === cam.camera_id;

              return (
                <article
                  key={cam.camera_id}
                  className={`camera-tile ${isSim ? 'is-simulated' : ''} ${isErr ? 'is-error' : ''}`}
                >
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'flex-start',
                      justifyContent: 'space-between',
                      gap: 8,
                    }}
                  >
                    <div>
                      <div style={{ fontWeight: 600, fontSize: 13 }}>{cam.name}</div>
                      <div className="mono" style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                        {cam.camera_id} · {cam.zone_id}
                      </div>
                    </div>

                    <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
                      {cam.source_type !== 'SIMULATED' && (
                        <span className="badge badge-neutral">{cam.source_type}</span>
                      )}
                      {isSim ? (
                        <span className="badge badge-simulated">SIMULATED</span>
                      ) : (
                        <span className="badge badge-real">REAL</span>
                      )}
                    </div>
                  </div>

                  {/* Privacy-preserving telemetry viewport (never raw video) */}
                  <div
                    style={{
                      backgroundColor: 'var(--bg-canvas)',
                      border: '1px solid var(--border-subtle)',
                      borderRadius: 'var(--radius-sm)',
                      padding: '14px 12px',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 10,
                    }}
                  >
                    <div>
                      <div style={{ fontSize: 10, textTransform: 'uppercase', color: 'var(--text-muted)' }}>
                        Edge Count
                      </div>
                      <div className="mono" style={{ fontSize: 22, fontWeight: 700 }}>
                        {cam.person_count ?? 0}
                      </div>
                    </div>

                    <div style={{ textAlign: 'right' }}>
                      <span
                        className={`badge ${
                          cam.status === 'connected'
                            ? 'badge-normal'
                            : cam.status === 'reconnecting'
                              ? 'badge-warning'
                              : 'badge-critical'
                        }`}
                      >
                        {cam.status === 'disconnected' && <WifiOff size={11} />}
                        {cam.status}
                      </span>
                      <div className="mono" style={{ fontSize: 11, color: 'var(--text-secondary)', marginTop: 4 }}>
                        {(cam.fps ?? 0).toFixed(1)} FPS
                      </div>
                    </div>
                  </div>

                  {cam.last_error && (
                    <div
                      style={{
                        fontSize: 11,
                        color: '#FCA5A5',
                        backgroundColor: 'var(--status-critical-bg)',
                        padding: '5px 8px',
                        borderRadius: 4,
                      }}
                    >
                      Error: {cam.last_error}
                    </div>
                  )}

                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                    <span className="mono" style={{ fontSize: 10, color: 'var(--text-muted)' }}>
                      {cam.last_frame_at
                        ? `Last frame: ${new Date(cam.last_frame_at).toLocaleTimeString()}`
                        : 'No telemetry yet'}
                    </span>

                    <div style={{ display: 'flex', gap: 6 }}>
                      <button
                        type="button"
                        className="btn btn-sm"
                        disabled={isBusy}
                        onClick={() => setCalibratingCamera(cam)}
                        title="Calibrate camera homography"
                      >
                        <Crosshair size={12} />
                        <span>Calibrate</span>
                      </button>
                      <button
                        type="button"
                        className="btn btn-sm"
                        disabled={isBusy}
                        onClick={() =>
                          handleAction(cam.camera_id, () => onReconnectCamera(cam.camera_id))
                        }
                        title="Reconnect camera"
                      >
                        <RefreshCw size={12} />
                        <span>Reconnect</span>
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        disabled={isBusy}
                        onClick={() =>
                          handleAction(cam.camera_id, () => onRemoveCamera(cam.camera_id))
                        }
                        title="Remove camera"
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>

      {calibratingCamera && (
        <CalibrationModal
          camera={calibratingCamera}
          onClose={() => setCalibratingCamera(null)}
        />
      )}

      {pairModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Connect Phone Camera QR"
          style={{
            position: 'fixed',
            inset: 0,
            backgroundColor: 'rgba(5, 8, 13, 0.78)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: 16,
            zIndex: 1200,
          }}
        >
          <div className="aegis-panel" style={{ width: '100%', maxWidth: 400, padding: 20 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 700 }}>
                <Smartphone size={18} color="var(--accent-primary)" />
                <span>Connect Phone Camera</span>
              </div>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => setPairModalOpen(false)}
                aria-label="Close"
              >
                <X size={14} />
              </button>
            </div>

            {pairLoading || !pairInfo ? (
              <div style={{ padding: 24, textAlign: 'center', fontSize: 13, color: 'var(--text-muted)' }}>
                Generating one-use 5-minute pairing QR…
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 12 }}>
                <img
                  src={pairInfo.qrDataUrl}
                  alt="Phone camera pairing QR code"
                  style={{ width: 220, height: 220, borderRadius: 8, background: '#fff', padding: 6 }}
                />
                <div style={{ fontSize: 12, color: 'var(--text-secondary)', textAlign: 'center', lineHeight: 1.5 }}>
                  Scan this one-use QR on your phone (expires in{' '}
                  <strong>{Math.round(pairInfo.expires_in_seconds / 60)} min</strong>). Allow camera
                  and optional site GPS. Uploads 640px JPEG frames (~2/sec) held in RAM only.
                </div>
                <input
                  className="input"
                  readOnly
                  value={pairInfo.pairing_url}
                  onClick={(e) => (e.currentTarget as HTMLInputElement).select()}
                  style={{ width: '100%', fontSize: 11 }}
                />
                <div style={{ display: 'flex', gap: 8, width: '100%' }}>
                  <button
                    type="button"
                    className="btn btn-sm"
                    style={{ flex: 1 }}
                    onClick={() => navigator.clipboard?.writeText(pairInfo.pairing_url)}
                  >
                    Copy Link
                  </button>
                  <a
                    href={pairInfo.pairing_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn btn-primary btn-sm"
                    style={{ flex: 1, textAlign: 'center', textDecoration: 'none' }}
                  >
                    Open Link
                  </a>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
