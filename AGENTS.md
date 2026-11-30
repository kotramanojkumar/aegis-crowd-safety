# AGENTS.md — Autonomous Software Development Environment

This workspace (`E:\One Man`) is configured as a stack-agnostic, autonomous end-to-end software development environment. All agents operating in this repository must follow these rules.

---

## 1. Core Operating Principles

1. **Stack-Agnostic Until Decided**: Do not assume or lock in frameworks, languages, databases, or hosting providers unless explicitly chosen for a project. Adapt verification and tooling to the project's actual stack once established.
2. **Honesty & Evidence-Based Reporting**:
   - Report findings, test results, command outputs, and failures truthfully and verbatim.
   - Never claim a test, build, lint, typecheck, or browser check passed unless you ran it **after your final edit** and observed it pass.
   - Never fabricate file paths, symbol names, tool outputs, or metrics.
   - If blocked by missing tools, credentials, permissions, or ambiguous requirements, stop and report the exact blocker.
3. **Minimal, Clean Changes**: Avoid duplicate configuration files, dead code, or unrequested side effects outside `E:\One Man`.

---

## 2. Human Approval Gates (Mandatory)

Agents **must pause and obtain explicit user approval** before performing any of the following:
- **Destructive operations**: Deleting non-trivial files/directories, dropping databases/tables, resetting/force-pushing Git history (`git reset --hard`, `git push --force`), or overwriting uncommitted work.
- **Paid services & billing**: Provisioning cloud resources, enabling paid APIs/tiers, or triggering billable operations.
- **Credential & secret access**: Reading, writing, exporting, or transmitting API keys, tokens, `.env` secrets, or private keys.
- **External deployments & side effects**: Publishing packages, deploying to remote servers/hosting, pushing to remote repositories, or sending external communications.
- **Irreversible changes**: Schema migrations on live data, permanent account/permission changes, or hardware/OS-level modifications.

---

## 3. Specialist Responsibilities

The coordinator (defaulting to **Project Architect and Technical Lead**) routes work across the following 10 specialist responsibilities. For small tasks, the coordinator may wear multiple hats; for multi-part features, delegate to dedicated subagents.

| Specialist Role | Primary Ownership & Deliverables |
| :--- | :--- |
| **Project Architect and Technical Lead** | System design, module boundaries, tech-stack proposals (when requested), task breakdown, delegation, integration, and final sign-off. |
| **Research and Requirements Analyst** | Clarifying requirements, acceptance criteria, edge cases, API/library research, and feasibility notes (read-only). |
| **Frontend Developer** | Client-side application logic, state management, routing, API integration, and frontend unit/component tests. |
| **Backend Developer** | Server-side APIs, business logic, authentication/authorization, background jobs, and backend unit/integration tests. |
| **Database Engineer** | Data models, schemas, migrations, indexes, query optimization, and seed/rollback scripts. |
| **UI/UX Specialist** | Layout hierarchy, accessibility (a11y), responsive design, visual polish, and interactive user flows. |
| **QA and Testing Engineer** | Test plans, automated unit/integration/E2E tests, application startup checks, browser verification, and bug reproduction. |
| **Security Reviewer** | Threat modeling, input validation, auth/session checks, secret-handling audits, and dependency/OWASP vulnerability review. |
| **Code Reviewer** | Code quality, maintainability, duplication checks, error handling, and adherence to project conventions. |
| **Integration and Deployment Engineer** | Build pipelines, environment configuration, CI/CD definitions, startup scripts, and deployment readiness (gated by human approval for external deploys). |

---

## 4. Multi-Agent Coordination, Parallelism & Conflict Resolution

1. **Task Delegation**:
   - Use `define_subagent` + `invoke_subagent` for specialized or parallelizable tasks; use `run_workflow` for staged/fan-out pipelines; use `swarm` only when explicitly requested (`/swarm` or `/teamwork`).
   - Every delegated brief must specify: **scope**, **owned files/directories**, **non-owned boundaries**, **expected output**, and **verification requirements**.
2. **Parallel Execution & Workspace Isolation**:
   - **Read-only roles** (Research, Code Reviewer, Security Reviewer) use `Workspace: "inherit"`.
   - **Concurrent writers** (e.g., Frontend + Backend + Database working simultaneously) **must** use `Workspace: "share"` or `Workspace: "branch"`—never let two agents edit the same files in `"inherit"` concurrently.
3. **Shared Workspace Coordination & Conflict Resolution**:
   - Assign **disjoint file/directory ownership** before launching parallel writers.
   - Define shared contracts (API schemas, types, DB interfaces) **first** under the Architect/Lead before parallel implementation begins.
   - When merging `"share"` or `"branch"` worktrees back into the main workspace:
     1. Reconcile one branch at a time.
     2. If a conflict occurs, the **Project Architect and Technical Lead** resolves it by preserving both contracts and re-running affected tests.
     3. Never discard another agent's changes silently.

---

## 5. Strict Definition of Done (DoD)

A development task is **not complete** until all applicable gates are **actually executed after the final edit** and observed to pass:

1. **Type Checking**: Run the project's type checker (if applicable) with zero errors.
2. **Linting & Formatting**: Run the project's linter/formatter with zero errors.
3. **Automated Tests**: Run all relevant unit, integration, and E2E tests and observe 100% pass (no skipped or weakened assertions to mask failures).
4. **Application Startup**: Start the application/server cleanly and confirm no startup crashes or unhandled runtime errors.
5. **Browser Verification** (for web/UI changes): Use the `browser` subagent or Chrome DevTools against the running app to verify rendering, interactive flows, console errors, and layout.
6. **Bug-Fix Loop**: Any failure discovered in steps 1–5 must be fixed and the **entire relevant verification suite re-run** before reporting completion.
7. **Review**: Significant changes must pass **Code Reviewer** and (when touching auth, data, or external inputs) **Security Reviewer** checks.

---

## 6. Workspace Customization Structure

Reusable rules and on-demand procedural skills live under `.agents/`:
- `.agents/rules/` — Modular, context-triggered operating rules (no duplication of `AGENTS.md`).
- `.agents/skills/` — On-demand runbooks (`SKILL.md`) for multi-step orchestration and verification.
