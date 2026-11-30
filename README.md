# Aegis Crowd Safety

Privacy-preserving, real-time crowd density estimation, bottleneck detection, and pedestrian responder dispatch.

## Core Principles
- **Privacy by Design**: Zero face recognition, zero biometrics, and **0-second raw frame persistence** (strictly RAM-only processing on the edge). See [docs/privacy.md](./docs/privacy.md).
- **Permissive Licensing**: All core models, runtimes, and infrastructure components are vetted in [eval/LICENSE_REGISTRY.md](./eval/LICENSE_REGISTRY.md) (no AGPL-3.0, no RSALv2/SSPLv1).
- **Windows-Native Edge + Docker Infra**: PostgreSQL 16 + PostGIS, Valkey 8, and OSRM (`foot.lua`) run in Docker, while `/edge` and `mediamtx.exe` run natively on Windows for direct USB webcam access.

## Repository Layout
- `infra/` — Docker Compose stack (`postgres`, `valkey`, `osrm`), `.env.example`, and `mediamtx.yml` (`record: no`).
- `sim/` — Synthetic crowd scenario and telemetry generator.
- `eval/` — Evaluation harnesses and [LICENSE_REGISTRY.md](./eval/LICENSE_REGISTRY.md).
- `docs/` — Architecture decisions ([DECISIONS.md](./docs/DECISIONS.md)), privacy architecture ([privacy.md](./docs/privacy.md)), engineering targets ([metrics.md](./docs/metrics.md)), benchmark log ([EVAL_RESULTS.md](./docs/EVAL_RESULTS.md)), and Windows setup ([WINDOWS_SETUP.md](./docs/WINDOWS_SETUP.md)).
- `.github/workflows/ci.yml` — Automated `ruff`, `mypy`, `pytest`, and frontend `tsc --noEmit` checks.

> **Benchmark Status**: No benchmarks have been run yet. All metrics in [docs/metrics.md](./docs/metrics.md) are **UNVERIFIED engineering targets**; see [docs/EVAL_RESULTS.md](./docs/EVAL_RESULTS.md).

## Quickstart (Windows)
Follow the step-by-step instructions in [docs/WINDOWS_SETUP.md](./docs/WINDOWS_SETUP.md).
