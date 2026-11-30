# Aegis Crowd Safety — Project & Report Audit (`REPORT.md`)

**Audit Scope**: Verification of `REPORT.md` and Phase 7 documentation (`README.md`, `INSTALL.md`, `USER_GUIDES.md`, `CAMERA_SETUP.md`, `CALIBRATION.md`, `DEPLOYMENT.md`, `DELIVERY_SUMMARY.md`, `docs/ARCHITECTURE.md`, `docs/SECURITY_FINDINGS.md`, `docs/EVALUATION.md`) against the actual codebase at Phase 7 checkpoint `8b426c0`.

---

## 1. Verification Summary (Codebase vs. Documentation)

| Audit Area | Status | Findings |
| :--- | :---: | :--- |
| **Objectives vs. Implemented Features** | **PASS** | All 6 stated objectives map directly to implemented modules (`edge/`, `backend/`, `dashboard/`, `responder-pwa/`). |
| **Architecture vs. Source Code** | **PASS** | All referenced file paths, classes, and routes exist in the repository (`YOLOXNanoDetector`, `ByteTracker`, `TripwireCounter`, `HybridOccupancyEstimator`, `HomographyCalibrator`, `DangerZoneMonitor`, `PhysicsCongestionDetector`, `RegimeAdaptiveController`, FastAPI v0.3.0, React/Vite apps). |
| **Algorithms vs. Implementation** | **PASS** | Parameters match source: YOLOX 416×416, pad 114, strides 8/16/32, conf ≥ 0.25, NMS 0.45 (`edge/detection/yolox_onnx.py`); ByteTrack high ≥ 0.5, low ≥ 0.1, α = 0.65, decay 0.9 (`edge/tracking/bytetrack.py`); Kalman Q = 0.5, R = 4.0, ±1.96√P (`edge/fusion/hybrid_estimator.py`); Regime switcher θ_high = 0.72 (window 3), θ_low = 0.43 (window 5) (`edge/fusion/regime_switcher.py`); Incident dedup 50 m / 300 s and escalation 60s / 180s / 300s (`backend/incidents/dedup_and_escalation.py`). |
| **Evaluation Results vs. Reports** | **PASS** | All measured metrics (`83 passed`, `28.69 FPS`, `11.61 ms p50`, `14.86 ms p95`, `14.606 ms WS p50`) and `SIMULATED` metrics (`2.0245` hybrid RMSE, `49.5%` compute savings, `20.97%` dispatch ETA reduction) match `docs/EVALUATION.md` verbatim. |
| **Security Claims vs. Findings** | **PASS** | `SEC-001`–`SEC-011` status (8 fixed, 3 open Medium: `SEC-007`, `SEC-008`, `SEC-009`) matches `docs/SECURITY_FINDINGS.md`. |
| **Bibliographic Citations** | **NEEDS WORK** | References in `REPORT.md` correctly avoid fabricated DOIs/authors, but 5 academic entries remain marked `[CITATION VERIFICATION REQUIRED]`. |

---

## 2. Factual Inconsistencies & Documentation Notes Found

1. **Duplicate/Earlier Report File (`docs/CAPSTONE_REPORT_AND_PAPER.md`)**:
   - An earlier draft exists at `docs/CAPSTONE_REPORT_AND_PAPER.md` alongside the canonical Phase 7 top-level `REPORT.md`.
   - **Action**: Treat `REPORT.md` as the primary submission draft and archive/ignore `docs/CAPSTONE_REPORT_AND_PAPER.md` to avoid submitting conflicting versions.
2. **Security Numbering Reconciliation (`docs/SECURITY_AUDIT.md` vs. `docs/SECURITY_FINDINGS.md`)**:
   - `docs/SECURITY_AUDIT.md` uses slightly different numbering for `SEC-002`–`SEC-006` compared to `docs/SECURITY_FINDINGS.md` (which is the canonical Phase 6–7 register used in `REPORT.md`). Both are reconciled inside `docs/SECURITY_FINDINGS.md`.
3. **Unverified Static Analysis Tools (`ruff` & `mypy`)**:
   - `pyproject.toml` and `INSTALL.md` list `ruff` and `mypy` in `[dev]`, and `.github/workflows/ci.yml` configures them, but `python -m ruff` and `python -m mypy` are not installed in the active Windows Python environment. `REPORT.md` accurately keeps them in the `12 NOT VERIFIED` items.

---

## 3. Missing Academic Details in `REPORT.md` (Corrections Needed Before Faculty Submission)

The following academic formatting and content additions are required before submitting `REPORT.md` to the VIT Vellore B.Tech CSE panel (without altering verified technical claims):

1. **Front Matter & Institutional Metadata**:
   - Add Title Page (VIT Vellore, School of Computer Science and Engineering, Course Code, Student Name(s) & Registration Number(s), Guide Name & Designation, Academic Year).
   - Add Certificate, Declaration, Acknowledgement, Table of Contents, List of Figures, List of Tables, and List of Abbreviations.
2. **Formal Bibliographic Verification (`[CITATION VERIFICATION REQUIRED]`)**:
   - Verify and complete exact authors, full titles, publication venues, years, and DOIs/URLs for:
     - YOLOX (`Megvii-BaseDetection/YOLOX`, arXiv / official release)
     - ByteTrack (`ifzhang/ByteTrack`, ECCV / official repo)
     - DM-Count (NeurIPS / official repo)
     - Fruin (1971) Pedestrian Planning and Design (Level of Service thresholds)
     - ShanghaiTech & UCF-QNRF dataset papers
     - Indian Digital Personal Data Protection (DPDP) Act, 2023 (official Gazette citation)
   - **Rule**: Do NOT invent any author, year, venue, or DOI; verify each against official publisher records before insertion.
3. **Structured Literature Review Table (Section 5)**:
   - Convert the bulleted literature review into a structured comparison table (Work/Method, Dataset/Model, Strengths, Limitations, License, Gap Addressed by Aegis).
4. **Embedded Figures & Screenshots (Sections 8, 9, 11)**:
   - Include numbered figures from `docs/ARCHITECTURE.md` (System Architecture, Data Flow, Kalman Fusion, Incident FSM) and actual Dashboard/VenueMap/CameraWall screenshots captured during Phase 3/6 verification.
5. **Expanded Implementation & Schema Tables (Section 9)**:
   - Add a summary table of the 9 PostgreSQL/PostGIS tables (`backend/migrations/001_initial_schema.sql`) and key REST/WebSocket endpoints (`backend/routes/`), clearly noting that live PostgreSQL runtime remains `NOT VERIFIED`.
6. **Non-Publication & Prototype Scope Statement**:
   - Keep explicit wording that this is an unpublished B.Tech capstone prototype (no patent or journal publication claimed).

---

## 4. Approval Note

Per instructions, `REPORT.md` has **not** been modified. Review the checklist above and approve if you want `REPORT.md` updated with institutional front matter, structured tables, and verified citations.
