# Stage 14.5.6 — Bibliography and DOI Verification Audit

**Date:** 2026-12-06  
**Verification Method:** Authoritative `https://doi.org/api/handles/<doi>` resolution check on all 8 references in [stage14_9_verified_bibliography.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage14_9_verified_bibliography.md).

---

## 1. DOI Resolution & Venue Audit

| # | Citation | Listed DOI | Handle API `responseCode` | Resolved Target | Peer-Reviewed vs. Preprint Note |
|---|---|---|---|---|---|
| 1 | Farnebäck (2003), *SCIA 2003* | `10.1007/3-540-45103-X_50` | `1` (Valid) | `link.springer.com` | **Peer-reviewed proceedings** (LNCS 2749) |
| 2 | Shao et al. (2018), *CrowdHuman* | `10.48550/arXiv.1805.00123` | `1` (Valid) | `arxiv.org` | **Preprint** (explicitly labelled arXiv) |
| 3 | Li et al. (2018), *CSRNet* (*CVPR*) | `10.1109/CVPR.2018.00120` | `1` (Valid) | `ieeexplore.ieee.org` | **Peer-reviewed proceedings** (CVPR) |
| 4 | Wang et al. (2020), *DM-Count* (*NeurIPS*) | `10.48550/arXiv.2009.13077` | `1` (Valid) | `arxiv.org` | **Minor Correction:** Listed with arXiv DOI instead of NeurIPS proceedings citation |
| 5 | Zhang et al. (2022), *ByteTrack* (*ECCV*) | `10.48550/arXiv.2110.06864` | `1` (Valid) | `arxiv.org` | **Minor Correction:** Listed with arXiv DOI instead of ECCV LNCS DOI (`10.1007/978-3-031-20047-2_1`) |
| 6 | Stanciu et al. (2021), *ACM EdgeSys* | `10.1145/3434770.3459735` | `1` (Valid) | `dl.acm.org` | **Peer-reviewed workshop proceedings** |
| 7 | Chakole et al. (2022), *JPCS* | `10.1088/1742-6596/2273/1/012023` | `1` (Valid) | `iopscience.iop.org` | **Peer-reviewed conference series** |
| 8 | Brazauskas et al. (2024), *Cerberus* (*EdgeSys*) | `10.1145/3642968.3654817` | `1` (Valid) | `dl.acm.org` | **Peer-reviewed workshop proceedings** |

---

## 2. Citation-to-Claim Mapping

- **Optical Flow (`PerZoneMotionAnalyzer`):** `[1]` (Farnebäck 2003), `[7]` (Chakole et al. 2022)
- **Anonymous Detection/Tracking (`PersonTracker`):** `[5]` (Zhang et al. 2022, ByteTrack)
- **Dense-Crowd Limitation Contrast:** `[2]` (Shao et al. 2018), `[3]` (Li et al. 2018), `[4]` (Wang et al. 2020)
- **Privacy Architecture Comparison:** `[6]` (Stanciu et al. 2021), `[8]` (Brazauskas et al. 2024)

**Verdict:** **`PASS WITH MINOR CORRECTIONS`** (all 8 DOIs resolve with `responseCode=1`; recommend updating `[4]` and `[5]` to their official NeurIPS/ECCV proceedings DOIs rather than arXiv DOIs).
