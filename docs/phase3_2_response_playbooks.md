# Phase 3.2: Intelligent Emergency Response Playbook Engine

## Overview
Phase 3.2 connects CrowdGuard AI's incident lifecycle to a configurable, role-specific emergency response playbook engine with versioning, supervisor approvals, controlled escalation, notification deduplication, and execution analytics.

## Database Models (`backend/app/models.py`)
- `ResponsePlaybook`: Playbook metadata, category/severity mapping, optional `venue_id` (platform default when `NULL`), activation state, active version, and escalation/reminder timers.
- `PlaybookVersion`: Immutable version snapshots with escalation conditions.
- `PlaybookStep`: Ordered advisory actions with `responsible_role`, `requires_approval`, and `estimated_minutes`.
- `PlaybookExecution`: Execution instance linked to an `Incident`, tracking status (`active|completed|escalated|cancelled`), optimistic concurrency `version`, `escalation_level`, and `last_notification_key` for deduplication.
- `PlaybookActionExecution`: Per-step execution state (`pending|in_progress|completed|blocked|skipped`), required `reason` for blocked/skipped steps, timestamps, and approval state.
- `PlaybookApproval`: Supervisor/admin approval or rejection records.
- `PlaybookAuditEvent`: Complete audit trail of playbook and execution actions.

## Initial Playbook Library (`backend/app/playbook_templates.py`)
Seeds 10 configurable operational example playbooks idempotently at startup (`PB-HIGH-DENSITY`, `PB-EXIT-CONGESTION`, `PB-COUNTERFLOW`, `PB-BOTTLENECK`, `PB-RESTRICTED-ZONE`, `PB-DANGEROUS-MOVEMENT`, `PB-ENVIRONMENTAL-RISK`, `PB-CAMERA-FAILURE`, `PB-MEDICAL-ASSISTANCE`, `PB-CRITICAL-MULTI-ZONE`). All templates carry an explicit notice that they are configurable operational examples, not universally approved emergency procedures.

## Backend APIs (`backend/app/routes_playbooks.py`)
- `GET /api/v1/playbooks`, `GET /api/v1/playbooks/{id}`, `POST /api/v1/playbooks`, `PUT /api/v1/playbooks/{id}`, `POST /api/v1/playbooks/{id}/activate`, `POST /api/v1/playbooks/{id}/deactivate`
- `GET /api/v1/playbooks/analytics`
- `GET /api/v1/incidents/{id}/recommended-playbook`, `GET /api/v1/incidents/{id}/playbook-executions`, `POST /api/v1/incidents/{id}/playbook-executions`
- `POST /api/v1/playbook-executions/{exec_id}/actions/{action_id}`
- `POST /api/v1/playbook-executions/{exec_id}/actions/{action_id}/approve`
- `POST /api/v1/playbook-executions/{exec_id}/escalate`
- `POST /api/v1/playbook-executions/check-escalations`

## Frontend (`frontend/src/PlaybooksPanel.tsx`, `frontend/src/IncidentPlaybookDrawer.tsx`, `frontend/src/IncidentsPanel.tsx`)
- **Playbooks Tab**: Analytics KPIs, disclaimer banner, category/venue filters, template & custom playbook cards, activation toggle, and versioned step editor.
- **Incidents Integration**: Recommended playbook card, one-click initiation, ordered checklist with role badges, Start/Complete/Block/Skip controls, supervisor Approve/Reject buttons, escalation button, and action history timeline.

## Privacy & Safety
- No facial recognition, biometric identification, cross-camera identity matching, or persistent video/frame storage.
- Advisory-only steps: playbooks never trigger dangerous physical actions automatically.
