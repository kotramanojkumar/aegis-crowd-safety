---
trigger: model_decision
description: >-
  Load when delegating work to multiple subagents, running parallel tasks,
  managing isolated workspaces, or resolving merge/file conflicts.
---

# Multi-Agent Coordination & Conflict Resolution

## Pre-Delegation Checklist
1. **Lock Contracts First**: Before spawning parallel writers, finalize shared interfaces (API endpoints, DTOs/types, DB schema contracts).
2. **Partition Ownership**: Assign explicit, non-overlapping file or directory paths to each agent.
3. **Choose Workspace Mode**:
   - Read-only tasks (`research`, `Code Reviewer`, `Security Reviewer`): `Workspace: "inherit"`.
   - Single writer: `Workspace: "inherit"`.
   - Parallel writers: `Workspace: "share"` or `Workspace: "branch"` per writer.

## Handoff Contract
Every subagent prompt must include:
- **Role & Goal**: What the agent owns and what "done" looks like.
- **File Scope**: Exact paths it may create or edit.
- **Constraints**: Stack/conventions and approval gates from `AGENTS.md`.
- **Verification**: Exact checks the subagent must run before reporting back.

## Conflict Resolution Protocol
1. Integrate completed `"share"`/`"branch"` changes sequentially into the main workspace.
2. On overlapping edits or interface mismatches:
   - Halt further merges.
   - Inspect both diffs against the agreed Architect contract.
   - Resolve in favor of contract compliance, then re-run typecheck, lint, and tests.
3. Report any unresolved ambiguity to the user rather than guessing.
