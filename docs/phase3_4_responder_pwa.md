# Phase 3.4: Responder Mobile Progressive Web Application (PWA)

## Overview
Phase 3.4 delivers a mobile-first, installable Progressive Web Application at `/responder` for authorized CrowdGuard AI responders, reusing the existing FastAPI + React + SQLAlchemy architecture and preserving all desktop Control Room routes and one-time `/respond/{token}` links.

## Architecture & Key Files
- **PWA Manifest & Icons**: `frontend/public/manifest.webmanifest`, `frontend/public/icons/pwa-192.svg`, `frontend/public/icons/pwa-512.svg`, linked from `frontend/index.html`.
- **Service Worker (`frontend/public/sw.js`)**: Caches only the non-sensitive static app shell (`/responder`, manifest, icons). Explicitly bypasses `/api/*` and `/ws/*` so no auth tokens or sensitive incident records are ever stored in public/shared caches. Supports `push` and `notificationclick`.
- **Backend PWA APIs (`backend/app/routes_responder_pwa.py`)**:
  - `GET /api/v1/pwa/me`: Authenticated responder home metrics, availability, priority assignments, notifications, and VAPID status.
  - `GET /api/v1/pwa/assignments`, `GET /api/v1/pwa/assignments/{id}`: Strictly scoped to `responder_id == linked_responder.id` (`403` otherwise).
  - `POST /api/v1/pwa/assignments/{id}/action`: Validated state transitions (`acknowledged`, `accepted`, `rejected` with mandatory reason, `en_route`, `on_scene`, `assisting`, `completed`) with `expected_version` optimistic locking (`409`).
  - `POST /api/v1/pwa/assignments/{id}/playbook-step`: Responder checklist execution (`in_progress`, `completed`, `blocked`, `request_approval`) enforcing supervisor approval rules without allowing template modification.
  - `POST /api/v1/pwa/assignments/{id}/communicate`: Structured communication (`request_assistance`, `notify_supervisor`, `report_blocked`, `operational_note`, `request_reassignment`).
  - `POST /api/v1/pwa/push/subscribe`, `DELETE /api/v1/pwa/push/subscribe`, `GET /api/v1/pwa/push/status`: Web Push subscription lifecycle (requires browser/OS notification permission and `CS_VAPID_PUBLIC_KEY` / private VAPID key on server; falls back gracefully to in-app notifications).
  - `POST /api/v1/pwa/sync`: Revalidates authorization and `expected_version` per queued offline operation, returning `applied`, `conflict`, or `rejected`.
- **Mobile Frontend (`frontend/src/ResponderPwaApp.tsx`)**: Bottom-nav mobile shell (`Home`, `Assignments`, `Profile`), offline banner, local queue that never marks updates successful until confirmed by `/api/v1/pwa/sync`, large touch-friendly action controls, playbook checklist, and structured communication.
