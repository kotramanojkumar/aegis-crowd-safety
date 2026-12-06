# Stage 11.3 — Independent Crowd-Risk Annotation Guidelines

**Date:** 2026-12-06  
**Annotator Count:** `1` (single independent researcher annotator; **Cohen's kappa ($\kappa$) cannot be computed** and is explicitly reported as `NOT APPLICABLE — single annotator`)

---

## 1. Purpose

Define pre-specified, video-agnostic human annotation rules for segmenting pedestrian video clips into non-overlapping `1.0`-second evaluation windows (`15` frames/window at `15.0 FPS`) and assigning ground-truth crowd-risk labels **prior to** running the CrowdGuard AI detection, tracking, optical-flow, and ATZRI pipeline.

---

## 2. Windowing & Label Definitions

Each `1.0`-second window is assigned one primary ground-truth binary hazard label (`HAZARD = True` vs. `BENIGN = False`) and an ordinal severity (`LOW`, `MODERATE`, `HIGH`, `CRITICAL`):

- **`LOW` (`BENIGN`)**: $\le 6$ visible pedestrians in normal-sized open walkway, sparse spacing ($< 1.0\text{ person/m}^2$ visual equivalent), calm walking speed, no opposing bottleneck crush, no restricted-area intrusion.
- **`MODERATE` (`BENIGN` for HIGH/CRITICAL alert threshold)**: `7–10` pedestrians or mild localized clustering without physical compression, erratic surging, or restricted intrusion.
- **`HIGH` (`HAZARD`)**: Sustained high density / congestion ($\ge 11$ pedestrians in frame or severe bottleneck compression), rapid erratic panic/surge motion, sustained opposing counterflow jam, or unauthorized restricted-zone entry.
- **`CRITICAL` (`HAZARD`)**: Extreme crush / fall-risk density, stampede-like multi-directional surge, or immediate life-safety hazard.

---

## 3. Pre-Run Ground-Truth Labels (Observed Visually from Frame Contact Sheets)

`samples/demo_crowd.mp4` and `samples/demo.mp4` share identical SHA-256 (`e725a3e1...`), so only the `2` unique local video clips are annotated:

1. **`samples/demo_crowd.mp4`** (`640x360`, `15.0 FPS`, `60` frames = `4` complete `1.0s` windows):
   - Visual observation (`f=0, 20, 40, 59`): Street-side bus stop scene with `2–4` calm pedestrians walking casually along an open sidewalk.
   - Ground truth for windows `W0 [0–1s]`, `W1 [1–2s]`, `W2 [2–3s]`, `W3 [3–4s]`: **`LOW` (`BENIGN`)**.
2. **`samples/crossing_test.mp4`** (`640x360`, `15.0 FPS`, `80` frames = `5` complete `1.0s` windows + `5` trailing frames):
   - Visual observation (`f=0, 26, 53, 79`): Synthetic horizontal-panning cutout of `1–2` pedestrians against a solid dark background.
   - Ground truth for windows `W0 [0–1s]` through `W4 [4–5s]`: **`LOW` (`BENIGN`)**.

**Total Annotated Windows:** `9` `1.0s` windows (`0` `HAZARD`, `9` `BENIGN`).  
**Limitation:** Because neither local video contains genuine crowd-crush, panic-surge, or high-density hazards, this dataset can empirically measure **specificity, false-alert rate, false HIGH/CRITICAL rate, and score stability**, but **cannot measure real-world hazard sensitivity/recall or F1**.
