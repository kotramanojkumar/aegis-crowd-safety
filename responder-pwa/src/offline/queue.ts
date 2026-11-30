/**
 * Resilient localStorage-backed offline action queue for Aegis Responder PWA.
 *
 * Queues responder mutations (ack, resolve, availability) while offline or
 * when network requests fail, and replays them in FIFO order upon reconnect.
 */

export type OfflineActionType = 'ack' | 'resolve' | 'availability';

export interface OfflineAction {
  idempotency_key: string;
  client_ts: string;
  action_type: OfflineActionType;
  target_id: string;
  payload: Record<string, unknown>;
}

export interface EnqueueOfflineActionInput {
  action_type: OfflineActionType;
  target_id: string;
  payload?: Record<string, unknown>;
  idempotency_key?: string;
  client_ts?: string;
}

export interface OfflineActionHandlers {
  ack: (action: OfflineAction, token: string) => Promise<unknown>;
  resolve: (action: OfflineAction, token: string) => Promise<unknown>;
  availability: (action: OfflineAction, token: string) => Promise<unknown>;
}

export interface FlushQueueResult {
  attempted: number;
  succeeded: number;
  failed: number;
  remaining: OfflineAction[];
  lastError?: string;
}

export const OFFLINE_QUEUE_STORAGE_KEY = 'aegis_responder_offline_queue_v1';

function generateIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `aegis-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function isValidOfflineAction(value: unknown): value is OfflineAction {
  if (!value || typeof value !== 'object') {
    return false;
  }
  const candidate = value as Record<string, unknown>;
  const validType =
    candidate.action_type === 'ack' ||
    candidate.action_type === 'resolve' ||
    candidate.action_type === 'availability';

  return (
    validType &&
    typeof candidate.idempotency_key === 'string' &&
    candidate.idempotency_key.length > 0 &&
    typeof candidate.client_ts === 'string' &&
    typeof candidate.target_id === 'string' &&
    candidate.target_id.length > 0 &&
    typeof candidate.payload === 'object' &&
    candidate.payload !== null
  );
}

function readQueueFromStorage(): OfflineAction[] {
  try {
    if (typeof window === 'undefined' || !window.localStorage) {
      return [];
    }
    const raw = window.localStorage.getItem(OFFLINE_QUEUE_STORAGE_KEY);
    if (!raw) {
      return [];
    }
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed.filter(isValidOfflineAction);
  } catch {
    return [];
  }
}

function writeQueueToStorage(actions: OfflineAction[]): void {
  try {
    if (typeof window === 'undefined' || !window.localStorage) {
      return;
    }
    if (actions.length === 0) {
      window.localStorage.removeItem(OFFLINE_QUEUE_STORAGE_KEY);
      return;
    }
    window.localStorage.setItem(OFFLINE_QUEUE_STORAGE_KEY, JSON.stringify(actions));
  } catch {
    // Ignore storage quota or private-mode errors to avoid crashing UI.
  }
}

/**
 * Returns all pending offline actions in FIFO order.
 */
export function getPendingActions(): OfflineAction[] {
  return readQueueFromStorage();
}

/**
 * Enqueues an offline action into localStorage in FIFO order.
 * Deduplicates by idempotency_key if already present.
 */
export function enqueueOfflineAction(
  input: EnqueueOfflineActionInput,
): OfflineAction {
  const action: OfflineAction = {
    idempotency_key: input.idempotency_key ?? generateIdempotencyKey(),
    client_ts: input.client_ts ?? new Date().toISOString(),
    action_type: input.action_type,
    target_id: input.target_id,
    payload: input.payload ?? {},
  };

  const current = readQueueFromStorage();
  const alreadyExists = current.some(
    (item) => item.idempotency_key === action.idempotency_key,
  );
  if (!alreadyExists) {
    current.push(action);
    writeQueueToStorage(current);
  }
  return action;
}

/**
 * Replays queued actions in FIFO order using the provided handlers.
 * Removes only succeeded items; keeps failed items in order for retry.
 */
export async function flushOfflineQueue(
  token: string,
  handlers: OfflineActionHandlers,
): Promise<FlushQueueResult> {
  const pending = readQueueFromStorage();
  if (!token || pending.length === 0) {
    return {
      attempted: 0,
      succeeded: 0,
      failed: 0,
      remaining: pending,
    };
  }

  let succeeded = 0;
  let failed = 0;
  let lastError: string | undefined;
  const remaining: OfflineAction[] = [];

  for (const action of pending) {
    const handler = handlers[action.action_type];
    try {
      await handler(action, token);
      succeeded += 1;
    } catch (err) {
      failed += 1;
      remaining.push(action);
      if (err instanceof Error && err.message) {
        lastError = err.message;
      } else {
        lastError = `Failed to replay ${action.action_type} action`;
      }
    }
  }

  writeQueueToStorage(remaining);

  return {
    attempted: pending.length,
    succeeded,
    failed,
    remaining,
    ...(lastError ? { lastError } : {}),
  };
}
