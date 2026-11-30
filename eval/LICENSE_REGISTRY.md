# License & Dataset Restriction Registry

This registry tracks verified software licenses and dataset usage restrictions for Aegis Crowd Safety. Any new model, runtime, or infrastructure dependency must be vetted here before integration.

## Approved Software & Model Components

| Component | Role | Verified License | Commercial Use | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **YOLOX** (YOLOX-Nano) | Sparse/medium crowd object detection | **Apache-2.0** | Permitted | Replaces AGPL-3.0 YOLO variants. |
| **DM-Count** | High-density crowd counting & density map estimation | **MIT** | Permitted | Used when crowd density exceeds detector separation limits. |
| **ByteTrack** | Multi-object tracking (ephemeral IDs in RAM only) | **MIT** | Permitted | Used for flow/velocity & bottleneck detection; no cross-camera re-ID. |
| **ONNX Runtime** | Cross-platform CPU/GPU model inference | **MIT** | Permitted | Primary inference runtime for edge. |
| **OpenVINO** | Intel CPU/iGPU inference acceleration | **Apache-2.0** | Permitted | Optional execution provider on Intel Windows hardware. |
| **Tauri v2** | Desktop operator shell | **MIT / Apache-2.0** (dual) | Permitted | Lightweight native Windows shell around the web UI. |
| **Valkey** (v8) | In-memory pub/sub & ephemeral state store | **BSD-3-Clause** | Permitted | Selected over Redis (RSALv2/SSPLv1). |
| **OSRM** (`osrm-backend`) | Pedestrian responder routing (`foot.lua`) | **BSD-2-Clause** | Permitted | Self-hosted routing engine in Docker. |
| **MediaMTX** | Local RTSP/WebRTC media router (`mediamtx.exe`) | **MIT** | Permitted | Runs natively on Windows with `record: no`. |
| **`mkcert`** | Local LAN HTTPS certificate generation | **BSD-3-Clause** | Permitted | Enables secure phone camera ingest on LAN without public CA. |
| **`pywebpush`** | Web Push notifications for responder alerts | **MPL-2.0** | Permitted (file-level copyleft) | Keep `pywebpush` unmodified as an external library dependency. |

---

## Dataset Restrictions

| Dataset | License / Terms | Permitted Use in Aegis | Restricted / Prohibited |
| :--- | :--- | :--- | :--- |
| **ShanghaiTech** (Part A & B) | **Non-commercial research only** | Academic/internal evaluation & benchmarking only. | **NO** commercial model training, **NO** redistribution of dataset or weights trained exclusively on it for commercial products. |
| **UCF-QNRF** | **Non-commercial research only** | Academic/internal evaluation & benchmarking only. | **NO** commercial model training or redistribution. |

---

## Rejected Components

| Component | License | Reason for Rejection |
| :--- | :--- | :--- |
| **Ultralytics YOLO** (YOLOv5/v8/v11) | **AGPL-3.0** | Strong network copyleft incompatible with Aegis permissive licensing and commercial deployment requirements. Replaced by **YOLOX (Apache-2.0)**. |
| **Redis** (7.4+) | **RSALv2 / SSPLv1** | Source-available restrictive licenses. Replaced by **Valkey 8 (BSD-3-Clause)**. |

---

## Verified Model Checkpoints

| Checkpoint | Path | Release & URL | Licence | Size (bytes) | Locally Calculated SHA-256 | Notes |
| :--- | :--- | :--- | :--- | :---: | :--- | :--- |
| `yolox_nano.onnx` | `models/yolox_nano.onnx` | `Megvii-BaseDetection/YOLOX` tag `0.1.1rc0` (`https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_nano.onnx`) | **Apache-2.0** | `3,659,407` | `C789161ED43C8269FCD4E67C67EEEB4E80C622DA2EB296A20BC6007BD18A0B7D` | Pretrained on COCO 2017 (annotations CC BY 4.0, images Flickr ToU); no independent SHA-256 published on release page. |
