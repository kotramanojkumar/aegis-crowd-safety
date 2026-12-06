# Stage 11.1 — MOT17 Tracking Validation Protocol & Feasibility Assessment

**Date:** 2026-12-06  
**Status:** `NOT EVALUATED` (Blocked on monolithic `5.86 GB` dataset packaging and missing evaluation dependencies)

---

## 1. Objective

Evaluate CrowdGuard AI's tracking pipeline (`models/person-detector.pt` YOLOv8n + ByteTrack via `ultralytics`) on a standard multi-object tracking benchmark (MOT17) to measure MOTA, IDF1, HOTA, ID switches, and fragmentations, **without** automatically downloading the full multi-gigabyte archive unless a small, officially permitted subset can be fetched cleanly.

---

## 2. Feasibility Probe Results (Measured)

An automated HTTP `HEAD` probe and local environment check were executed on `2026-12-06`:

| Resource / Package | Status | Measured Detail |
|---|---|---|
| `https://motchallenge.net/data/MOT17.zip` | `HTTP 200` | `5,860,214,001` bytes (`5.46 GiB` / `5.86 GB`) monolithic archive |
| `https://motchallenge.net/data/MOT17Labels.zip` | `HTTP 200` | `10,107,022` bytes (`9.64 MiB`, annotations only, no video/image frames) |
| `https://motchallenge.net/data/MOT17-02-FRCNN.zip` | `HTTP 404` | Not served as an individual sequence archive |
| `https://motchallenge.net/data/MOT17-04-FRCNN.zip` | `HTTP 404` | Not served as an individual sequence archive |
| `motmetrics` Python package | `NOT_INSTALLED` | Not present in `.venv` |
| `scipy` Python package | `NOT_INSTALLED` | Not present in `.venv` |
| `lap` Python package | `INSTALLED` | Present in `.venv` (used internally by Ultralytics ByteTrack) |

---

## 3. Decision

Because `motchallenge.net` does not expose per-sequence image downloads (`HTTP 404` on individual sequence archives) and only distributes the monolithic `5.86 GB` `MOT17.zip` bundle—and because Stage 11 prohibits downloading the full multi-gigabyte archive automatically or installing new packages—Stage 11.1 is **terminated at feasibility** and recorded as **`NOT EVALUATED`**.

No MOTA, IDF1, HOTA, or ID-switch values are estimated or fabricated.
