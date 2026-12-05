# Phase 3.3: Responder Management and Intelligent Dispatch

## Overview
Phase 3.3 expands CrowdGuard AI's responder contacts into a full Responder Management & Intelligent Dispatch Engine integrated with Incidents (Phase 3.1) and Response Playbooks (Phase 3.2), while preserving one-time no-login `/respond/{token}` links and strict privacy guarantees.

## Database Models & Migrations (`backend/app/models.py`, `backend/app/db.py`)
- Extended `Responder` with `role`, `skills`, `venue_id`, `assigned_zones`, `availability_status`, `active_assignment_count`, `account_status`, `current_zone_id`, `location_sharing_enabled` (default `False`), `location_confidence`, and `location_updated_at`.
- Added `ResponderTeam`, `ResponderSkill`, `ResponderAvailability`, `ResponderZoneAssignment`, `DispatchAssignment`, `DispatchStatusEvent`, `ResponderNotification`, and `DispatchAuditEvent`.

## Backend Capabilities (`backend/app/routes_responders.py`)
1. **Teams, Skills & Registry**: Seeds 6 operational teams and 8 core skills; supports CRUD, availability transitions/overrides with audit history, and manual/supervisor zone check-ins.
2. **Intelligent Recommendation Engine (`POST /api/v1/incidents/{id}/responder-recommendations`)**:
   - Scores active, available responders using configurable weights for availability, required skills, role compatibility, operational zone match (explicitly labeled as zone assignment, not GPS distance), and current workload.
   - Excludes `unavailable` and `off_duty` responders unless an explicit supervisor override is requested.
   - Requires supervisor authorization before any dispatch is created.
3. **Dispatch Lifecycle (`POST /api/v1/dispatches`, `/transition`, `/reassign`)**:
   - Enforces valid state transitions (`draft -> authorized -> dispatched -> acknowledged -> accepted -> en_route -> on_scene -> assisting -> completed`, plus `rejected`, `reassigned`, `cancelled`).
   - Requires a rejection reason, enforces `expected_version` optimistic concurrency (`409`), prevents duplicate active assignments (`409`), and records `arrived_at` only upon explicit `on_scene` transition.
4. **Notifications & Analytics**:
   - Deduplicates dispatch notifications via `dedup_key` and supports safe retries (`POST /api/v1/dispatches/{id}/notifications/retry`).
   - `GET /api/v1/dispatches/analytics` computes responder availability, active dispatches, pending acknowledgements, completion/rejection/reassignment rates, and measured response durations.

## Frontend (`frontend/src/RespondersPanel.tsx`, `frontend/src/IncidentDispatchDrawer.tsx`)
- Upgraded Responders tab with KPI cards, responder registration with skills/teams, intelligent recommendation cards with suitability scores & reasons, active dispatch table with lifecycle buttons, searchable directory, and non-covert Operational Zone Assignments view.
- Integrated `IncidentDispatchDrawer` into `IncidentsPanel.tsx`.
