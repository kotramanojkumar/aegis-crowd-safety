import { useEffect, useRef, useState } from 'react';
import { Camera, CheckCircle2, MapPin, Shield, Wifi, AlertTriangle } from 'lucide-react';
import { apiClient, ApiError } from '../api/client';

export interface PhonePairCaptureProps {
  pairToken: string;
  onExit?: () => void;
}

export function PhonePairCapture({ pairToken, onExit }: PhonePairCaptureProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const timerRef = useRef<number | null>(null);

  const [statusText, setStatusText] = useState('Redeeming one-use pairing QR…');
  const [errorText, setErrorText] = useState<string | null>(null);
  const [cameraId, setCameraId] = useState<string | null>(null);
  const [cameraToken, setCameraToken] = useState<string | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [gpsConsent, setGpsConsent] = useState(false);
  const [coords, setCoords] = useState<{ lat: number; lon: number } | null>(null);
  const [framesSent, setFramesSent] = useState(0);
  const [lastCount, setLastCount] = useState<number>(0);

  const gpsConsentRef = useRef(gpsConsent);
  const coordsRef = useRef(coords);
  useEffect(() => {
    gpsConsentRef.current = gpsConsent;
    coordsRef.current = coords;
  }, [gpsConsent, coords]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const redeemed = await apiClient.redeemPairingToken(pairToken);
        if (cancelled) return;
        setCameraId(redeemed.camera_id);
        setCameraToken(redeemed.camera_token);
        setStatusText('Pairing redeemed. Tap "Start Camera Stream" to allow camera access.');
      } catch (err) {
        if (cancelled) return;
        const msg =
          err instanceof ApiError
            ? err.detail
            : err instanceof Error
              ? err.message
              : 'Pairing token invalid or expired.';
        setErrorText(msg);
        setStatusText('Pairing failed');
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [pairToken]);

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) window.clearInterval(timerRef.current);
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
      }
    };
  }, []);

  const handleToggleGps = () => {
    if (gpsConsent) {
      setGpsConsent(false);
      setCoords(null);
      return;
    }
    if (!('geolocation' in navigator)) {
      setErrorText('GPS geolocation is not supported on this device.');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setCoords({ lat: pos.coords.latitude, lon: pos.coords.longitude });
        setGpsConsent(true);
        setErrorText(null);
      },
      (err) => {
        setErrorText(`Location permission denied: ${err.message}`);
      },
      { enableHighAccuracy: true, timeout: 10000 },
    );
  };

  const handleStartStream = async () => {
    if (!cameraId || !cameraToken) return;
    setErrorText(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setErrorText(
        'Camera access requires a trusted HTTPS page (or localhost on the same device).',
      );
      return;
    }
    try {
      const media = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 640 } },
        audio: false,
      });
      streamRef.current = media;
      if (videoRef.current) {
        videoRef.current.srcObject = media;
        await videoRef.current.play();
      }
      setStreaming(true);
      setStatusText('Streaming 640px JPEG frames (~2 FPS) to Aegis RAM inference');

      timerRef.current = window.setInterval(async () => {
        const video = videoRef.current;
        const canvas = canvasRef.current;
        if (!video || !canvas || video.videoWidth === 0) return;

        const targetWidth = Math.min(640, video.videoWidth);
        const scale = targetWidth / video.videoWidth;
        const targetHeight = Math.max(1, Math.round(video.videoHeight * scale));
        canvas.width = targetWidth;
        canvas.height = targetHeight;
        const ctx = canvas.getContext('2d');
        if (!ctx) return;
        ctx.drawImage(video, 0, 0, targetWidth, targetHeight);
        const dataUrl = canvas.toDataURL('image/jpeg', 0.72);
        try {
          const res = await apiClient.uploadPhoneFrame(cameraId, cameraToken, dataUrl, {
            gps_consent: gpsConsentRef.current,
            lat: coordsRef.current?.lat,
            lon: coordsRef.current?.lon,
          });
          setFramesSent((n) => n + 1);
          setLastCount(res.person_count);
        } catch (err) {
          setErrorText(err instanceof Error ? err.message : 'Frame upload failed');
        }
      }, 500);
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : 'Camera permission denied.');
    }
  };

  const handleStopStream = () => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setStreaming(false);
    setStatusText('Stream paused');
  };

  return (
    <div
      style={{
        minHeight: '100vh',
        background: 'var(--bg-canvas)',
        color: 'var(--text-primary)',
        padding: 16,
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'flex-start',
      }}
    >
      <div className="aegis-panel" style={{ width: '100%', maxWidth: 460, padding: 20 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 14 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <Shield size={22} color="var(--accent-primary)" />
            <div>
              <h1 style={{ fontSize: 16, fontWeight: 700, margin: 0 }}>AEGIS PHONE CAMERA</h1>
              <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                {cameraId ? `Camera: ${cameraId}` : 'One-use QR Pairing'}
              </div>
            </div>
          </div>
          {onExit && (
            <button type="button" className="btn btn-ghost btn-sm" onClick={onExit}>
              Dashboard
            </button>
          )}
        </div>

        <div
          style={{
            padding: '10px 12px',
            borderRadius: 'var(--radius-sm)',
            background: 'rgba(6, 182, 212, 0.08)',
            border: '1px solid var(--border-subtle)',
            fontSize: 12,
            marginBottom: 12,
            display: 'flex',
            alignItems: 'center',
            gap: 8,
          }}
        >
          {streaming ? <Wifi size={15} color="#10B981" /> : <CheckCircle2 size={15} color="#06B6D4" />}
          <span>{statusText}</span>
        </div>

        {errorText && (
          <div
            style={{
              padding: '10px 12px',
              borderRadius: 'var(--radius-sm)',
              background: 'rgba(239, 68, 68, 0.14)',
              border: '1px solid rgba(239, 68, 68, 0.35)',
              color: '#FCA5A5',
              fontSize: 12,
              marginBottom: 12,
              display: 'flex',
              alignItems: 'center',
              gap: 8,
            }}
          >
            <AlertTriangle size={15} />
            <span>{errorText}</span>
          </div>
        )}

        <div
          style={{
            position: 'relative',
            background: '#05080D',
            borderRadius: 'var(--radius-md)',
            overflow: 'hidden',
            aspectRatio: '4 / 3',
            marginBottom: 12,
            border: '1px solid var(--border-subtle)',
          }}
        >
          <video
            ref={videoRef}
            playsInline
            muted
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
          <canvas ref={canvasRef} style={{ display: 'none' }} />
        </div>

        <div style={{ display: 'flex', gap: 8, marginBottom: 12, flexWrap: 'wrap' }}>
          {!streaming ? (
            <button
              type="button"
              className="btn btn-primary"
              style={{ flex: 1 }}
              disabled={!cameraToken}
              onClick={handleStartStream}
            >
              <Camera size={15} />
              <span>Start Camera Stream</span>
            </button>
          ) : (
            <button
              type="button"
              className="btn btn-danger"
              style={{ flex: 1 }}
              onClick={handleStopStream}
            >
              Stop Stream
            </button>
          )}

          <button type="button" className="btn btn-ghost" onClick={handleToggleGps}>
            <MapPin size={15} color={gpsConsent ? '#10B981' : undefined} />
            <span>{gpsConsent ? 'GPS On' : 'Share Site GPS'}</span>
          </button>
        </div>

        <div style={{ fontSize: 11, color: 'var(--text-muted)', lineHeight: 1.5 }}>
          <div>Frames uploaded: <strong>{framesSent}</strong> · Latest RAM count: <strong>{lastCount}</strong></div>
          <div>GPS locates this phone camera/site only, never people in the image. Frames are held in RAM for inference and never recorded.</div>
        </div>
      </div>
    </div>
  );
}
