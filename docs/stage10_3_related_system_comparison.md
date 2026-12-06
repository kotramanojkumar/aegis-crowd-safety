# Stage 10.3 — Related System & Literature Comparison Matrix

**Legend:** `Verified in CrowdGuard AI` | `Not currently implemented` | `Not independently validated`

| Capability | CrowdGuard AI Status | Cerberus (EdgeSys '24) | Stanciu et al. (EdgeSys '21) | CSRNet / DM-Count Pipelines | Commercial VMS (Typical) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Person Detection** | **Verified in CrowdGuard AI** (YOLOv8n, `COCO128` `AP50=0.6360`) | Face-detection based | Wi-Fi / probe based | Point/density map | Varies (often GPU) |
| **Anonymous Tracking** | **Not independently validated** (ByteTrack implemented; MOT17 unmeasured) | Local tracking | Bloom filter hashes | None | Often Re-ID / biometric |
| **Dense Crowd Counting** | **Not currently implemented** (detection-only `COCO128` MAE `0.5952`) | Edge counting | Aggregate count | Density regression (ShanghaiTech) | Varies |
| **Motion & Counterflow** | **Verified in CrowdGuard AI** (`PerZoneMotionAnalyzer` + tripwires) | No | Flow via hashes | No | Basic motion |
| **Multi-Signal + Env Risk (ATZRI)** | **Not independently validated** (synthetic ablation verified; real emergencies unvalidated) | No | No | No | Simple threshold rules |
| **Zero Disk Video & No Biometrics** | **Verified in CrowdGuard AI** (`data/` FS diff `[]`, no face rec) | Edge-local (uses face det) | Cryptographic (no video) | Research scripts | Usually records video |
| **Multi-Venue RBAC & Incident PWA** | **Verified in CrowdGuard AI** (9 roles, playbooks, `/respond/{token}`) | No | No | No | Enterprise VMS only |
| **CPU-Only Real-Time Execution** | **Verified in CrowdGuard AI** (`14.1 FPS` USB, `19.1 FPS` sample, `4`-cam `17–21 FPS`) | Edge SBC | Lightweight | Heavy on CPU | Often requires GPU |
