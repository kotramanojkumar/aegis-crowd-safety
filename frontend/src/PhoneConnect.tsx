import { useEffect, useRef, useState } from "react";
import { Smartphone, Radio, RefreshCw, StopCircle, Battery, AlertTriangle } from "lucide-react";

export function PhoneConnect() {
  const token = new URLSearchParams(window.location.search).get("token") || "";
  const [deviceName, setDeviceName] = useState("Field Phone");
  const [facingMode, setFacingMode] = useState<"environment" | "user">("environment");
  const [streaming, setStreaming] = useState(false);
  const [statusText, setStatusText] = useState("Ready to pair. Camera & optional GPS permission will be requested.");
  const [remainingSec, setRemainingSec] = useState(1800);
  const [batteryPct, setBatteryPct] = useState<number | null>(null);
  const [gpsText, setGpsText] = useState("Not shared");

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const wakeLockRef = useRef<WakeLockSentinel | null>(null);
  const sessionRef = useRef<{ cameraId: string; ingestToken: string } | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const timerRef = useRef<number | null>(null);
  const countdownRef = useRef<number | null>(null);
  const watchIdRef = useRef<number | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);

  const isSecureContext = window.isSecureContext && Boolean(navigator.mediaDevices?.getUserMedia);

  useEffect(() => {
    if (token) {
      fetch(`/api/v1/mobile/pair-status?token=${encodeURIComponent(token)}`).catch(() => {});
    }
    const nav = navigator as unknown as { getBattery?: () => Promise<{ level: number }> };
    nav.getBattery?.().then((b) => setBatteryPct(Math.round(b.level * 100))).catch(() => {});
    return () => {
      stopStreaming();
    };
  }, [token]);

  async function startCameraStream(mode: "environment" | "user") {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
    }
    const media = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: mode, width: { ideal: 1280 }, height: { ideal: 720 } },
      audio: false,
    });
    streamRef.current = media;
    if (videoRef.current) {
      videoRef.current.srcObject = media;
      await videoRef.current.play();
    }
  }

  function openIngestWebSocket(cameraId: string, ingestToken: string) {
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const wsUrl = `${proto}://${window.location.host}/ws/mobile/${cameraId}/ingest?token=${encodeURIComponent(ingestToken)}`;
    const ws = new WebSocket(wsUrl);
    ws.binaryType = "arraybuffer";
    ws.onopen = () => setStatusText("Streaming live via WebSocket (8-10 FPS).");
    ws.onclose = () => {
      if (sessionRef.current) {
        setStatusText("WebSocket reconnecting...");
        reconnectTimerRef.current = window.setTimeout(() => {
          reconnectTimerRef.current = null;
          if (sessionRef.current) {
            openIngestWebSocket(sessionRef.current.cameraId, sessionRef.current.ingestToken);
          }
        }, 1500);
      }
    };
    wsRef.current = ws;
  }

  async function connectAndStream() {
    if (!isSecureContext) {
      setStatusText("Camera blocked: browser requires HTTPS (or localhost).");
      return;
    }
    if (!token) {
      setStatusText("Missing pairing token in URL.");
      return;
    }
    setStatusText("Pairing with Crowd Monitoring System...");
    try {
      const res = await fetch("/api/v1/mobile/connect", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Pair ${token}`,
        },
        body: JSON.stringify({ device_name: deviceName }),
      });
      const data = await res.json();
      if (!res.ok) {
        setStatusText(data.detail || "Pairing failed or token expired.");
        return;
      }
      sessionRef.current = { cameraId: data.camera_id, ingestToken: data.ingest_token };

      try {
        await startCameraStream(facingMode);
      } catch (camErr) {
        const msg = camErr instanceof Error ? camErr.message : "Camera permission denied";
        await fetch(`/api/v1/mobile/${data.camera_id}/diagnostics`, {
          method: "POST",
          headers: { "Content-Type": "application/json", Authorization: `Bearer ${data.ingest_token}` },
          body: JSON.stringify({ permissions_granted: false, error: msg }),
        }).catch(() => {});
        setStatusText(`Camera permission error: ${msg}`);
        return;
      }

      try {
        wakeLockRef.current = await navigator.wakeLock?.request("screen");
      } catch {
        // Wake lock optional
      }

      if (navigator.geolocation) {
        watchIdRef.current = navigator.geolocation.watchPosition(
          (pos) => {
            const lat = Number(pos.coords.latitude.toFixed(5));
            const lng = Number(pos.coords.longitude.toFixed(5));
            setGpsText(`${lat}, ${lng}`);
            if (sessionRef.current) {
              fetch(`/api/v1/mobile/${sessionRef.current.cameraId}/telemetry`, {
                method: "POST",
                headers: {
                  "Content-Type": "application/json",
                  Authorization: `Bearer ${sessionRef.current.ingestToken}`,
                },
                body: JSON.stringify({ lat, lng, battery_pct: batteryPct, facing_mode: facingMode }),
              }).catch(() => {});
            }
          },
          () => setGpsText("GPS unavailable"),
          { enableHighAccuracy: true, maximumAge: 5000 }
        );
      }

      openIngestWebSocket(data.camera_id, data.ingest_token);
      setStreaming(true);
      setRemainingSec(1800);

      const canvas = document.createElement("canvas");
      const ctx = canvas.getContext("2d");

      countdownRef.current = window.setInterval(() => {
        setRemainingSec((s) => {
          if (s <= 1) {
            stopStreaming();
            return 0;
          }
          return s - 1;
        });
      }, 1000);

      timerRef.current = window.setInterval(() => {
        const v = videoRef.current;
        const ws = wsRef.current;
        if (!v || !ctx || !ws || ws.readyState !== WebSocket.OPEN || v.videoWidth === 0) return;
        const w = 640;
        const h = Math.round((v.videoHeight / v.videoWidth) * w);
        canvas.width = w;
        canvas.height = h;
        ctx.drawImage(v, 0, 0, w, h);
        canvas.toBlob(
          (blob) => {
            if (blob && wsRef.current?.readyState === WebSocket.OPEN) {
              blob.arrayBuffer().then((buf) => wsRef.current?.send(buf)).catch(() => {});
            }
          },
          "image/jpeg",
          0.75
        );
      }, 115); // ~8.7 FPS
    } catch (err) {
      setStatusText(`Error: ${err instanceof Error ? err.message : "Unable to start camera"}`);
    }
  }

  async function stopStreaming() {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (countdownRef.current) {
      clearInterval(countdownRef.current);
      countdownRef.current = null;
    }
    if (reconnectTimerRef.current) {
      clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    if (watchIdRef.current !== null && navigator.geolocation) {
      navigator.geolocation.clearWatch(watchIdRef.current);
      watchIdRef.current = null;
    }
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (wakeLockRef.current) {
      wakeLockRef.current.release().catch(() => {});
      wakeLockRef.current = null;
    }
    if (sessionRef.current) {
      const sess = sessionRef.current;
      sessionRef.current = null;
      await fetch(`/api/v1/mobile/${sess.cameraId}/disconnect`, {
        method: "POST",
        headers: { Authorization: `Bearer ${sess.ingestToken}` },
      }).catch(() => {});
    }
    setStreaming(false);
  }

  async function flipCamera() {
    const next = facingMode === "environment" ? "user" : "environment";
    setFacingMode(next);
    if (streaming) {
      await startCameraStream(next).catch(() => {});
    }
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 p-4 flex flex-col items-center justify-center">
      <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900 p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Smartphone className="w-5 h-5 text-emerald-400" />
            <h1 className="font-semibold text-base">Mobile Camera Node</h1>
          </div>
          {batteryPct !== null && (
            <span className="inline-flex items-center gap-1 text-xs text-slate-400">
              <Battery className="w-3.5 h-3.5" /> {batteryPct}%
            </span>
          )}
        </div>

        {!isSecureContext && (
          <div className="rounded-xl border border-rose-500/40 bg-rose-950/60 p-3 text-xs text-rose-200 space-y-1">
            <div className="font-semibold flex items-center gap-1.5 text-rose-300">
              <AlertTriangle className="w-4 h-4" /> HTTPS Required for Phone Camera & GPS
            </div>
            <p>
              This page was opened over plain HTTP ({window.location.origin}). Mobile browsers block{" "}
              <code>getUserMedia</code> and GPS on insecure HTTP LAN addresses.
            </p>
            <p className="text-slate-300">
              Fix: Run <code>cloudflared tunnel --url http://localhost:5173</code> on your laptop and paste the{" "}
              <code>https://...trycloudflare.com</code> URL into the Connect Phone modal, or enable local HTTPS.
            </p>
          </div>
        )}

        {streaming && (
          <div className="rounded-lg bg-rose-500/20 border border-rose-500/40 px-3 py-2 flex items-center justify-between text-xs text-rose-200">
            <span className="inline-flex items-center gap-1.5 font-semibold">
              <Radio className="w-4 h-4 animate-pulse text-rose-400" /> THIS PHONE IS STREAMING
            </span>
            <span>Auto-stop: {Math.floor(remainingSec / 60)}m {remainingSec % 60}s</span>
          </div>
        )}

        <p className="text-xs text-slate-400">
          Consent: Video frames are analyzed in memory for anonymous crowd counting only (no facial recognition, no video recording).
        </p>

        <video ref={videoRef} playsInline muted className="w-full aspect-video rounded-lg bg-slate-950 object-cover border border-slate-800" />

        {!streaming ? (
          <div className="space-y-3">
            <input
              value={deviceName}
              onChange={(e) => setDeviceName(e.target.value)}
              placeholder="Device Name (e.g. Gate B Phone)"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            />
            <button
              onClick={connectAndStream}
              disabled={!isSecureContext}
              className="w-full rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 py-2.5 text-sm font-medium text-white"
            >
              Allow Camera & Start Streaming
            </button>
          </div>
        ) : (
          <div className="flex gap-2">
            <button onClick={flipCamera} className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-700 py-2 text-xs text-slate-200">
              <RefreshCw className="w-3.5 h-3.5" /> Flip ({facingMode === "environment" ? "Back" : "Front"})
            </button>
            <button onClick={stopStreaming} className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg bg-rose-600 hover:bg-rose-500 py-2 text-xs font-medium text-white">
              <StopCircle className="w-3.5 h-3.5" /> Stop
            </button>
          </div>
        )}

        <div className="text-[11px] text-slate-400 flex justify-between pt-1 border-t border-slate-800">
          <span>{statusText}</span>
          <span>GPS: {gpsText}</span>
        </div>
      </div>
    </div>
  );
}
