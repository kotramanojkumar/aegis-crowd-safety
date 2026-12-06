# Experimental Methodology (Frozen)

Separates:
- **Real Dataset:** `COCO128` (`126` paired images, `254` GT person boxes).
- **Tracking Feasibility:** `MOT17` (`5.86 GB` monolithic ZIP, `HTTP 404` per-sequence) -> `NOT EVALUATED`.
- **Local Sample Video:** `demo_crowd.mp4` + `crossing_test.mp4` (`9` `1.0 s` benign windows; `1` annotator).
- **Synthetic / Simulation:** Stage 11.2 (`10` scenarios × `40` steps, `7` configs) & Stage 12.5 EMA simulation (`5` `alpha` settings).
- **Hardware Benchmark:** Stage 11.4 (`5` trials/cfg, `PyTorch N=1,2,4,6` + `ONNX N=1`, `1.0 s` warmup, `5.0 s` window, RAM-preloaded).
- **Software & Privacy:** `pytest` (`116 passed`), Vitest (`5 passed`), `vite build`, `data/` FS scan.

Full details in [stage14_6_experimental_methodology.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage14_6_experimental_methodology.md).
