# Stage 11.0 — Reproducible Experimental Protocol

**Date:** 2026-12-06  
**Project:** CrowdGuard AI (`AI-Powered, Privacy-Preserving Crowd Monitoring, Risk Assessment and Emergency Response Management System`)  
**Workspace:** `C:\Users\manoj\Desktop\HACKATHON`  
**Artifact Config:** [stage11_0_config.json](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/stage11_0_config.json)

---

## 1. Experimental Scope and Non-Modification Guarantee

Stage 11 is strictly an **experimental validation and research contribution verification** stage.  
In accordance with the Stage 11 protocol:
- Production code (`backend/`, `vision/`, `frontend/`), ATZRI weights/thresholds (`vision/atzri.py`), database schemas, and UI/UX are **not modified**.
- All Stage 11 scripts, configs, and raw outputs are isolated under `experiments/stage11/`.
- All charts are generated from saved JSON/CSV outputs and stored under `docs/figures/`.
- No new packages are installed; no paid APIs, biometric identification, facial recognition, or persistent camera frame storage are used.

---

## 2. Hardware and Operating System Environment

| Parameter | Measured Value |
|---|---|
| Operating System | `Windows-11-10.0.26200-SP0` |
| CPU | Intel Core i7-1360P (`12` physical cores, `16` logical cores) |
| System RAM | `15.65 GB` |
| GPU / CUDA | Intel Iris Xe integrated graphics (`torch.cuda.is_available() == False`) |
| Git Branch / Commit | `main` @ `e7aa2b415284da7b9fbb74cbdb7602d450165f27` |

---

## 3. Software and Runtime Versions

| Component | Version |
|---|---|
| Python | `3.14.0` (`.venv`) |
| PyTorch | `2.14.1+cpu` |
| ONNX Runtime | `1.32.0` (`CPUExecutionProvider`, `AzureExecutionProvider`) |
| Ultralytics | `8.4.185` |
| OpenCV | `4.14.0` |
| NumPy | `2.5.4` |
| SQLAlchemy | `2.1.9` |
| psutil | `7.2.2` |
| Matplotlib | `3.11.2` |

---

## 4. Model and Sample Artifact Checksums (SHA-256)

| Artifact | Size (bytes) | SHA-256 |
|---|---|---|
| `models/person-detector.pt` | `5,613,764` | `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1` |
| `models/person-detector.onnx` | `10,741,398` | `5ca0add95b984adc17f4d4513b22d5d96f807684ffcc2857b8f0ccfd93fdb746` |
| `samples/demo_crowd.mp4` | `1,190,734` | `e725a3e1ff6be5cf12b625064ca0b40f8f50900d01572612221c206d8a13695b` |
| `samples/demo.mp4` | `1,190,734` | `e725a3e1ff6be5cf12b625064ca0b40f8f50900d01572612221c206d8a13695b` |
| `samples/crossing_test.mp4` | `145,423` | `26f2ac290f3545d22f84bc21468f94f09ab7c0ad7cea08a01be8319f8c37d7c5` |

> **Artifact Integrity Note:** `samples/demo_crowd.mp4` and `samples/demo.mp4` have identical SHA-256 digests (`e725a3e1...`) and are therefore treated as a single unique video source in Stage 11.3 to avoid duplicate-sample inflation.

---

## 5. Deterministic Seeds and Dataset Inventory

- **Deterministic Seeds:** `python_random = 42`, `numpy = 42`, `torch = 42` for all synthetic scenario generation and benchmark sampling.
- **Local Datasets:**
  - `data/datasets/coco128/`: `128` images / `128` label files (`126` strictly paired in Stage 9/10).
  - `samples/`: `2` distinct local video clips (`demo_crowd.mp4` and `crossing_test.mp4`).
- **External Benchmark Feasibility:** MOT17 single-sequence/subset feasibility is investigated in Stage 11.1 prior to any download.
