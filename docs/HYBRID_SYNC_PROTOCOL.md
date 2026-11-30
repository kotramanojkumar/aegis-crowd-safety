# Hybrid Edge-to-Cloud Synchronization Protocol

**Modules**: [`edge/sync/outbox.py`](../edge/sync/outbox.py) (`PersistentEdgeOutbox`, `CloudSyncWorker`) and [`backend/routes/sync.py`](../backend/routes/sync.py) (`POST /api/v1/sync/events`, `GET /api/v1/sync/status`).

---

## 1. Design Principles
- **Outbound Only**: The Windows venue edge connects outbound over HTTPS (`POST /api/v1/sync/events`) with a Bearer JWT; **no inbound ports** are opened on the venue computer.
- **Zero Media Upload**: `PersistentEdgeOutbox.enqueue()` explicitly rejects `frame_data`, `frame_b64`, `image_b64`, and `raw_frame`.
- **Restart-Safe Bounded Queue**: Backed by SQLite WAL (`max_queue_size = 10,000`), dropping oldest unacknowledged rows on overflow so memory and disk remain bounded.

## 2. Event Envelope & Idempotency
Every queued event carries:
- `event_id`: UUID v4
- `edge_id`: Installation identifier (`AEGIS_EDGE_ID`)
- `seq`: Monotonically increasing per-edge integer
- `event_type`: `telemetry.count` | `incident.upsert`
- `event_ts`: UTC ISO-8601 timestamp

The cloud endpoint tracks `(edge_id, event_id)` in `_SyncStateStore` so network retries return `duplicate_event_ids` and never create duplicate incidents (`IncidentDeduplicator` + `incident_id` check).

## 3. Conflict Handling & Authoritative Ownership
- **Stale-Write Protection**: If an incoming offline `telemetry.count` or `incident.upsert` has `event_ts < existing.updated_at`, the cloud records `stale_ignored_event_ids` and **does not** overwrite newer state.
- **Authoritative Ownership**:
  - **Edge Node**: Camera health, occupancy measurements (`telemetry.count`), edge danger-zone incident creation.
  - **Cloud / Responder**: Incident acknowledgements/assignments/resolutions, responder availability/GPS, administrative zone configuration.
- **Backoff & Status**: Failed deliveries trigger exponential backoff (`base_backoff_s * 2^attempts`, capped at `120 s`) and transition observable status across `CONNECTED`, `OFFLINE`, `SYNC_PENDING`, and `SYNC_FAILED`.
