# Target Engineering Metrics

> **IMPORTANT**: Every target metric listed below is an **UNVERIFIED engineering target**. No hardware benchmarks have been executed yet. See [EVAL_RESULTS.md](./EVAL_RESULTS.md) for current benchmark status.

## 1. Edge Inference & Ingest Targets (UNVERIFIED)

| Metric | Target (UNVERIFIED) | Notes / Scope |
| :--- | :--- | :--- |
| **USB / RTSP Edge Throughput** | `>= 8 FPS` on CPU | Measured on target Windows host CPU (ONNX Runtime / OpenVINO) without discrete GPU. |
| **Phone LAN HTTPS Ingest** | `640px` max width `@ 2 Hz` | JPEG frames over local Wi-Fi/LAN; capped to bound CPU and bandwidth. |
| **Frame Persistence** | `0 seconds` | Architectural invariant: strictly RAM-only, never written to disk. |

## 2. End-to-End Alerting & Routing Targets (UNVERIFIED)

| Metric | Target (UNVERIFIED) | Notes / Scope |
| :--- | :--- | :--- |
| **End-to-End Alert Latency (p95)** | `<= 5.0 seconds` | From threshold breach on `/edge` frame to alert delivery on `/backend` + operator dashboard / Web Push. |
| **OSRM Pedestrian Route Query (p95)** | `<= 250 ms` | Local Docker OSRM (`foot.lua` profile) route calculation for responder dispatch. |

## 3. Crowd Counting & Density Accuracy Targets (UNVERIFIED)

| Metric | Target (UNVERIFIED) | Notes / Scope |
| :--- | :--- | :--- |
| **Sparse/Medium Detection (YOLOX-Nano)** | TBD on target validation set | Tracked against non-commercial research benchmarks only (see `eval/LICENSE_REGISTRY.md`). |
| **Dense Crowd Counting (DM-Count)** | TBD MAE / RMSE | To be benchmarked in `/eval` before claiming accuracy numbers. |
