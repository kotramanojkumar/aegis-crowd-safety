# Phase 3.1: Complete Incident Management System

## Overview
Phase 3.1 upgrades CrowdGuard AI's alert-to-incident pipeline into a full lifecycle incident management system without storing video frames, snapshots, or biometric data.

## Key Capabilities Implemented
1. **Automatic Incident Creation & Correlation (`backend/app/vision_bridge.py`, `backend/app/routes_alerts.py`, `backend/app/routes_incidents.py`)**:
   - Qualifying high-risk alerts (`critical` severity or `restricted`, `danger`, `exit_congestion`, `fall`, `fight`, `fire_smoke`) automatically invoke `create_or_correlate_incident_from_alert`.
   - Duplicate active incidents in the same `zone_id` + `incident_type` are correlated into the existing active incident (updating `atzri_score`, `contributing_factors`, and appending a `correlated_alert` timeline event).
   - Manual `POST /api/v1/incidents` also prevents duplicate active incidents per zone + category (`409 Conflict`).
2. **Rich Incident Data Model (`backend/app/models.py`, `backend/app/db.py`)**:
   - Tracks `venue_id`, `zone_id`, `camera_id`, `incident_type`, `severity`, `atzri_score`, `contributing_factors`, `signal_confidence`, `signal_freshness`, `assigned_to`, `escalation_level`, `resolution_summary`, `version`, `created_at`, `updated_at`, `acknowledged_at`, `resolved_at`, `closed_at`, and full `events` audit trail.
3. **Lifecycle, Optimistic Concurrency & Access Control (`backend/app/routes_incidents.py`)**:
   - Dedicated endpoints: `POST /api/v1/incidents/{id}/acknowledge`, `/assign`, `/escalate`, `/resolve`, `/transition`, and `/notes`.
   - Invalid state transitions return `422 Unprocessable Entity`.
   - Optimistic locking via `expected_version` returns `409 Conflict` on stale concurrent updates.
   - Responder role cannot create incidents (`403 Forbidden`) and venue-scoped tokens enforce server-side venue isolation.
   - `/notes` restricts attachments to `.txt` and `.pdf` only, rejecting frame/image/video uploads.
4. **Analytics & Filtering (`GET /api/v1/incidents`, `GET /api/v1/incidents/stats`)**:
   - Filters by `status`, `severity`, `category`, `venue_id`, `zone_id`, `assigned_to`, and free-text `q`.
   - Computes `total`, `open`, `escalated`, breakdowns by status/severity/category, `avg_mtta_sec`, and `avg_mttr_sec`.
5. **Control Room UI (`frontend/src/IncidentsPanel.tsx`)**:
   - Displays KPI overview cards, multi-dimensional filters, Kanban & List views, and a detailed drawer with ATZRI/confidence/freshness metadata, Acknowledge/Assign/Escalate/Resolve controls, timeline, `.txt`/`.pdf` notes, and PDF export.
