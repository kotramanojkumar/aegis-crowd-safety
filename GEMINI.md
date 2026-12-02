# CrowdSafety Workspace Rules

PROJECT: CrowdSafety, an AI crowd monitoring and emergency response platform (web-only).
- Single administrator only. No roles, no multi-tenancy, no mobile app.
- Responders are contacts, not users; they use one-time token links.
- Privacy by default: anonymous counting, no face recognition, optional face blur.
- Monorepo: `/backend` `/vision` `/frontend` `/infra` `/docs` `/tests` `/samples`
- Each agent works only in its own folder. Contract changes go through `/docs/api.md`.
- Typed code, error handling, structured logging, unit tests, short doc note per feature.
- All secrets via environment variables. Never hardcode credentials.
- Produce a plan artifact before big changes and wait for approval.
- After every task: what changed, how to run it, how it was tested, known issues.
- Report measured numbers only. If something is untested or approximate, say so.
