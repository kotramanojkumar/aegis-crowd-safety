# Phase 3.5: Role-Based Access Control and Multi-Venue Management

## Overview
Phase 3.5 transforms CrowdGuard AI into a multi-organization, multi-venue platform with server-side permission-based RBAC, strict tenant/venue isolation, invitation lifecycle, venue switching, configuration inheritance, and immutable audit logging.

## Database Models (`backend/app/models.py`, `backend/app/db.py`)
- `Organization`, `OrganizationMembership`, `VenueMembership`, `Role`, `Permission`, `RolePermission`, `UserRoleAssignment`, `TeamVenueAssignment`, `UserInvitation`.
- Extended `Venue` (`organization_id`, `code`, `latitude`, `longitude`, `capacity`, `operating_status`, `settings`) and `AdminAccount` (`organization_id`, `venue_id`) with SQLite `ALTER TABLE` migrations.

## RBAC & Tenant Isolation (`backend/app/rbac.py`, `backend/app/routes_orgs_venues.py`)
- **Roles & Permissions**: Seeds 9 system roles (`super_admin`, `org_admin`, `venue_admin`, `ops_manager`, `security_supervisor`, `operator`, `technical_operator`, `medical_responder`, `responder`) and 20 granular permissions.
- **Server-Side Enforcement**: `require_permission`, `get_authorized_org_ids`, `get_authorized_venue_ids`, and `assert_venue_access` validate every request against server-side identity and memberships (IDOR and cross-tenant requests return `403 Forbidden`).
- **Venue Switching (`POST /api/v1/venues/{id}/switch`)**: Revalidates access on the backend and returns fresh venue-scoped permissions and effective configuration.
- **Configuration Inheritance (`GET /api/v1/config/effective`)**: Resolves `Platform Defaults -> Organization Defaults -> Venue Overrides`.
- **Invitations (`POST /api/v1/users/invite`, `/invitations/accept`)**: Token-hashed invitations with expiration enforcement.
- **Audit Logging (`GET /api/v1/audit/events`)**: Read-only scoped audit trail.

## Frontend (`frontend/src/OrgsVenuesPanel.tsx`, `frontend/src/App.tsx`)
- Added **Orgs & Venues** dashboard tab (Organization CRUD, Multi-Venue comparison, User Invitations, RBAC role overview, and Audit Log viewer).
- Added **Active Venue Selector** in the Control Room header calling `POST /api/v1/venues/{id}/switch`.
