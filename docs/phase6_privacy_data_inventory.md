# Phase 6: Privacy & Data Inventory

## 1. Core Privacy Guarantees
- **No Facial Recognition or Biometric Identification**: Only class-0 person bounding boxes (`ultralytics` YOLO) and anonymous temporary camera-scoped ByteTrack IDs are used in memory.
- **No Cross-Camera Identity Matching**: Tracking IDs are strictly scoped to individual camera workers and reset on restart.
- **No Persistent Video/Frame/Snapshot Storage on Incidents**: Incident records and playbooks never store frames or images (`/notes` accepts `.txt`/`.pdf` only).
- **No Covert Responder Tracking**: `Responder.location_sharing_enabled` defaults to `False`; zone updates require explicit manual check-in or supervisor assignment.

## 2. Data Inventory

| Data Category | Purpose | Storage Location | Retention | Access Control |
| :--- | :--- | :--- | :--- | :--- |
| User Accounts (`AdminAccount`) | Operator/responder authentication & RBAC | `admin_account` table (Argon2id password hash, Fernet TOTP) | Active lifecycle | Authenticated user / Super Admin |
| Aggregate Occupancy (`OccupancySnapshot`) | Crowd trend & congestion prediction | `occupancy_snapshots` table | `VenueSettings.retention_days` (default 14d) | Venue-scoped RBAC |
| Incidents & Playbooks | Emergency response lifecycle & audit | `incidents`, `playbook_*` tables | Operational retention | Venue-scoped RBAC |
| Responder Profiles & Dispatches | Coordinated incident dispatch | `responders`, `dispatch_assignments` | Active lifecycle | Venue-scoped RBAC; no covert GPS |
| Security Audit Logs | Accountability & forensics | `audit_log` (no passwords/tokens/keys) | Immutable append-only | `audit.read` permission |
| PWA Offline Queue | Temporary offline responder actions | Client `localStorage` (`cg_pwa_offline_queue_v1`) | Cleared on sync or logout | Same-origin responder session |
