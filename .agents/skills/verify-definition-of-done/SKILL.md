---
name: verify-definition-of-done
description: >-
  Stack-agnostic verification runbook for executing type checks, linters,
  automated tests, application startup, and browser verification after final edits.
---

# Verify Definition of Done

Run this checklist **after the final code edit** before reporting a task as complete.

## Steps

1. **Discover Project Checks**
   - Inspect project manifests (e.g., `package.json`, `pyproject.toml`, `Makefile`, CI configs) to identify the exact typecheck, lint, build, test, and start commands.

2. **Static Checks**
   - Run the project's type checker and linter.
   - Fix any errors before proceeding.

3. **Automated Test Suite**
   - Run unit, integration, and E2E tests.
   - Confirm all relevant tests pass with no relaxed or skipped assertions.

4. **Application Startup & Smoke Check**
   - Start the application/server and verify it boots cleanly without unhandled errors.

5. **Browser Verification** (when UI/web endpoints exist)
   - Delegate to the `browser` subagent to load the running local URL, test key interactive flows, check for console/network errors, and verify layout.

6. **Fix & Re-Verify**
   - If any step fails, fix the root cause and re-run the affected checks (and any downstream gates) after the final edit.

7. **Honest Summary**
   - Report the exact commands run, observed results, and any checks that were not applicable.
