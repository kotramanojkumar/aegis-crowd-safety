# Stage 10.6 — Research Contribution Selection

**Scoring Scale:** `1` (Weak/Unverified) to `5` (Strong/Verified) across 7 criteria: Novelty (N), Technical Depth (TD), Experimental Evidence (EE), Reproducibility (R), Practical Significance (PS), Publication Suitability (Pub), 3-Student B.Tech Feasibility (F).

| Candidate Direction | N | TD | EE | R | PS | Pub | F | Total (/35) | Assessment |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **A: Multi-signal temporal crowd risk (ATZRI)** | 3 | 4 | 3 | 5 | 5 | 4 | 5 | **29** | Strongest algorithmic hook if paired with human-labelled hazard video eval |
| **B: Privacy-preserving anonymous monitoring** | 3 | 3 | 4 | 5 | 5 | 3 | 5 | **28** | Strong architectural property, best as supporting pillar |
| **C: Integrated risk + responder coordination** | 2 | 4 | 4 | 4 | 5 | 3 | 5 | **27** | Strong systems engineering, lower standalone algorithmic novelty |
| **D: CPU-efficient privacy-preserving monitoring** | 3 | 4 | 4 | 5 | 5 | 4 | 5 | **30** | **Highest total** — backed by COCO128 GT, ONNX vs PyTorch trade-offs, & bounded CPU scheduler |
| **E: Multi-venue safety + explainable risk** | 2 | 4 | 4 | 4 | 4 | 3 | 5 | **26** | Good engineering scope; less suited as primary CS research claim |

## Selected Positioning
- **Primary Research Contribution:** **CPU-Efficient, Privacy-Preserving Real-Time Crowd Monitoring & Multi-Signal Temporal Risk Assessment (combining D + A)** — framing the bounded adaptive scheduler, PyTorch-vs-ONNX CPU trade-offs, and ATZRI 7+1 explainable risk index as a cohesive edge/workstation architecture.
- **Supporting Contributions:**
  1. **Zero-Persistence RAM-Only Privacy Architecture (B)** (camera-scoped ByteTrack, aggregate-only snapshots).
  2. **End-to-End Incident & One-Time-Token Responder Coordination (C)** (P1–P4 alert triage, playbooks, Responder PWA).
