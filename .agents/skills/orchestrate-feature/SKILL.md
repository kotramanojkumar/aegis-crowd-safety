---
name: orchestrate-feature
description: >-
  End-to-end multi-agent feature delivery workflow from requirements and
  architecture through parallel implementation, QA/browser verification,
  security/code review, and integration.
---

# Orchestrate Feature Workflow

Use this skill when building a non-trivial feature or system end-to-end across multiple specialist roles.

## Phases

1. **Requirements & Research** (`Research and Requirements Analyst`)
   - Clarify user goals, acceptance criteria, edge cases, and constraints.
   - Inspect existing files; ask the user if requirements are ambiguous.

2. **Architecture & Contract Design** (`Project Architect and Technical Lead`)
   - Define module boundaries, data flow, API/type contracts, and database changes.
   - Partition file ownership for downstream specialists.

3. **Parallel Implementation** (Isolated `"share"`/`"branch"` workspaces if concurrent)
   - **Database Engineer**: Schema, migrations, and data-access contracts.
   - **Backend Developer**: Services, endpoints, validation, and backend tests.
   - **Frontend Developer** + **UI/UX Specialist**: Components, state, accessibility, and frontend tests.

4. **QA & Verification** (`QA and Testing Engineer`)
   - Execute the `verify-definition-of-done` skill: typecheck, lint, unit/integration/E2E tests, app startup, and `browser` verification.
   - Loop with implementers on any failures until all checks pass after the final edit.

5. **Review** (`Code Reviewer` & `Security Reviewer`)
   - Audit diff for correctness, duplication, error handling, auth/validation, and secret safety.
   - Fix any findings and re-run verification.

6. **Integration Readiness** (`Integration and Deployment Engineer`)
   - Verify build/startup scripts and environment templates.
   - Request human approval before any external deployment or remote push.
