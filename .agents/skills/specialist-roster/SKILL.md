---
name: specialist-roster
description: >-
  Reference templates for defining and invoking the 10 specialist subagents
  (Architect, Analyst, Frontend, Backend, Database, UI/UX, QA, Security,
  Code Reviewer, Integration/Deployment) using define_subagent and invoke_subagent.
---

# Specialist Subagent Roster

Use these role definitions when calling `define_subagent` and `invoke_subagent`. Keep `EnableWriteTools: false` for read-only roles (`research-analyst`, `security-reviewer`, `code-reviewer`) and `Workspace: "share"` or `"branch"` for concurrent writers.

| Role | `TypeName` | Write Tools | Default Workspace | Core Focus |
| :--- | :--- | :--- | :--- | :--- |
| Project Architect & Tech Lead | `architect-lead` | `true` | `inherit` | System design, contracts, task split, merge resolution |
| Research & Requirements Analyst | `research-analyst` | `false` | `inherit` | Requirements, edge cases, codebase/API research |
| Frontend Developer | `frontend-dev` | `true` | `share` | Client UI logic, state, API integration, unit tests |
| Backend Developer | `backend-dev` | `true` | `share` | Server APIs, business logic, auth, integration tests |
| Database Engineer | `database-eng` | `true` | `share` | Schemas, migrations, indexes, query performance |
| UI/UX Specialist | `ui-ux-specialist` | `true` | `share` | Layout, accessibility (a11y), responsiveness, UX polish |
| QA & Testing Engineer | `qa-engineer` | `true` | `inherit` | Test suites, app startup, `browser` E2E verification |
| Security Reviewer | `security-reviewer` | `false` | `inherit` | Auth, input validation, secrets, OWASP audit |
| Code Reviewer | `code-reviewer` | `false` | `inherit` | Correctness, duplication, maintainability, conventions |
| Integration & Deployment Engineer | `integration-eng` | `true` | `inherit` | Build/CI/startup scripts (approval-gated for deploys) |

## Invocation Rule
Always include in the `Prompt`:
1. Owned files/directories and non-owned boundaries.
2. Reference to `AGENTS.md` Definition of Done and approval gates.
3. Exact evidence required in the subagent's final reply.
