import { useEffect, useRef, useState } from 'react';
import type { WsConnectionStatus, WsEvent } from '../contracts/types';
import { API_BASE_URL } from './client';

function resolveWsUrl(token: string | null): string {
  const metaEnv = (import.meta as ImportMeta & { env?: Record<string, unknown> }).env;
  const explicitWs = typeof metaEnv?.VITE_WS_URL === 'string' ? metaEnv.VITE_WS_URL : '';
  let base: string;
  if (explicitWs && explicitWs.trim().length > 0) {
    base = explicitWs.replace(/\/+$/, '');
  } else {
    const httpBase = API_BASE_URL.replace(/\/+$/, '');
    if (httpBase.startsWith('https://')) {
      base = `wss://${httpBase.slice('https://'.length)}/ws/dashboard`;
    } else if (httpBase.startsWith('http://')) {
      base = `ws://${httpBase.slice('http://'.length)}/ws/dashboard`;
    } else {
      const proto = typeof window !== 'undefined' && window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const host = typeof window !== 'undefined' ? window.location.host : '';
      base = `${proto}//${host}/ws/dashboard`;
    }
  }
  if (token) {
    const sep = base.includes('?') ? '&' : '?';
    return `${base}${sep}token=${encodeURIComponent(token)}`;
  }
  return base;
}

export interface UseAegisWebSocketOptions {
  token: string | null;
  enabled: boolean;
  onEvent: (event: WsEvent) => void;
}

export interface UseAegisWebSocketResult {
  status: WsConnectionStatus;
  lastMessageAt: string | null;
  reconnectAttempt: number;
}

export function useAegisWebSocket({
  token,
  enabled,
  onEvent,
}: UseAegisWebSocketOptions): UseAegisWebSocketResult {
  const [status, setStatus] = useState<WsConnectionStatus>('disconnected');
  const [lastMessageAt, setLastMessageAt] = useState<string | null>(null);
  const [reconnectAttempt, setReconnectAttempt] = useState<number>(0);

  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;

  useEffect(() => {
    if (!enabled || !token) {
      setStatus('disconnected');
      setReconnectAttempt(0);
      return;
    }

    let disposed = false;
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let attempt = 0;

    const connect = () => {
      if (disposed) return;
      setStatus(attempt === 0 ? 'connecting' : 'reconnecting');

      const url = resolveWsUrl(token);
      ws = new WebSocket(url);

      ws.onopen = () => {
        if (disposed) return;
        attempt = 0;
        setReconnectAttempt(0);
        setStatus('connected');
      };

      ws.onmessage = (msg) => {
        if (disposed) return;
        setLastMessageAt(new Date().toISOString());
        try {
          const raw = JSON.parse(String(msg.data)) as {
            event?: string;
            type?: string;
            ts?: string;
            data?: Record<string, unknown>;
            payload?: unknown;
          };
          if (!raw) return;

          // Normalize both backend envelope formats:
          // Format A: { event: "zone.count_updated" | "telemetry.count", data: {...}, ts }
          // Format B: { type: "telemetry_update", payload: {...} }
          const eventName = raw.event || raw.type || '';
          const eventData = (raw.data || raw.payload || {}) as Record<string, unknown>;
          const ts = raw.ts || new Date().toISOString();

          if (eventName === 'telemetry.count' || eventName === 'zone.count_updated' || eventName === 'telemetry_update') {
            const count = Number(eventData.count ?? eventData.person_count ?? 0);
            onEventRef.current({
              type: 'telemetry_update',
              payload: {
                zone_id: String(eventData.zone_id ?? ''),
                camera_id: String(eventData.camera_id ?? ''),
                ts,
                person_count: count,
                uncertainty_low: Math.max(0, count - 1),
                uncertainty_high: count + 2,
                density_p_m2: Number(eventData.density_p_m2 ?? 0),
                is_simulated: Boolean(eventData.is_simulated ?? false),
              },
            });
            return;
          }

          if (eventName === 'camera.health_changed' || eventName === 'camera_update') {
            onEventRef.current({
              type: 'camera_update',
              payload: eventData as unknown as WsEvent extends { type: 'camera_update'; payload: infer P } ? P : never,
            });
            return;
          }

          if (typeof raw.type === 'string') {
            onEventRef.current(raw as unknown as WsEvent);
          }
        } catch {
          // Ignore malformed frames rather than crashing the command UI
        }
      };

      ws.onerror = () => {
        // Error triggers onclose which schedules reconnect
      };

      ws.onclose = () => {
        if (disposed) return;
        attempt += 1;
        setReconnectAttempt(attempt);
        setStatus('reconnecting');
        const delayMs = Math.min(1000 * Math.pow(1.6, Math.min(attempt - 1, 6)), 10000);
        reconnectTimer = window.setTimeout(connect, delayMs);
      };
    };

    connect();

    return () => {
      disposed = true;
      if (reconnectTimer !== null) {
        window.clearTimeout(reconnectTimer);
      }
      if (ws) {
        ws.close();
      }
    };
  }, [token, enabled]);

  return { status, lastMessageAt, reconnectAttempt };
}
