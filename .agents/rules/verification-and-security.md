---
trigger: model_decision
description: >-
  Load when verifying the Definition of Done, running QA/security/code reviews,
  or checking whether an action requires human approval.
---

# Verification, Review & Approval Gates

## Approval Gate Check
Stop and ask the user before executing:
- Destructive file, database, or Git history operations (`rm -rf`, `DROP`, `git reset --hard`, `git push --force`).
- Any paid cloud/API provisioning or billable action.
- Reading, printing, or transmitting secrets/credentials.
- External deployments, package publishing, or remote pushes.

## Verification Evidence Standard
When reporting task completion, state only **directly observed** results:
- Exact command(s) executed after the final edit.
- Exit code and pass/fail counts.
- For UI/web apps: observed startup URL, `browser` subagent / DevTools findings, and any console/network errors.
- Any skipped checks and the exact reason why (e.g., "not applicable: no UI in this CLI task").
