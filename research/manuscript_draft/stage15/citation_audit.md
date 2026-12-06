# Stage 15 Citation Audit

**Date:** 2026-12-06  
**Audited Files:** [main.tex](file:///C:/Users/manoj/Desktop/HACKATHON/research/manuscript_draft/stage15/main.tex), [references.bib](file:///C:/Users/manoj/Desktop/HACKATHON/research/manuscript_draft/stage15/references.bib)

---

## 1. Discrepancy Caught in Raw PaperOrchestra Output (`paperorchestra_raw`)
- `HybridLiteratureAgent` added `Howard2019SearchingMobilenetv3` (`A. Howard et al., "Searching for MobileNetV3," 2019`) from Semantic Scholar without a verified DOI/venue and overwrote `references.bib` with only that single entry, leaving the other `8` cite keys undefined in `paperorchestra_raw/latex_writeup/references.bib`.
- **Remediation in `stage15/main.tex` & `stage15/references.bib`:** Removed `Howard2019SearchingMobilenetv3` and restored all `8` verified BibTeX entries so 100% of `\cite{...}` keys resolve cleanly.

## 2. Verified In-Text Citation Mapping (`8 / 8` Resolved)

| BibTeX Key | Author(s) & Year | Venue / Identifier | DOI Status (`doi.org`) | In-Text Role |
|---|---|---|---|---|
| `farneback2003two` | Farnebäck (2003) | *SCIA 2003*, LNCS 2749, `10.1007/3-540-45103-X_50` | `responseCode=1` | Dense optical flow basis |
| `shao2018crowdhuman` | Shao et al. (2018) | arXiv preprint, `10.48550/arXiv.1805.00123` | `responseCode=1` | Dense occluded benchmark contrast |
| `li2018csrnet` | Li et al. (2018) | *CVPR 2018*, `10.1109/CVPR.2018.00120` | `responseCode=1` | GPU density-map baseline contrast |
| `wang2020dmcount` | Wang et al. (2020) | *NeurIPS 33* + arXiv DOI `10.48550/arXiv.2009.13077` | `responseCode=1` | Modern density-map contrast |
| `zhang2022bytetrack` | Zhang et al. (2022) | *ECCV 2022*, LNCS 13661, `10.1007/978-3-031-20047-2_1` | `responseCode=1` | Appearance-free ByteTrack tracking |
| `stanciu2021privacy` | Stanciu et al. (2021) | *ACM EdgeSys '21*, `10.1145/3434770.3459735` | `responseCode=1` | Cryptographic edge privacy contrast |
| `chakole2022crowd` | Chakole et al. (2022) | *JPCS* 2273, `10.1088/1742-6596/2273/1/012023` | `responseCode=1` | Optical-flow anomaly consistency |
| `brazauskas2024cerberus` | Brazauskas et al. (2024) | *ACM EdgeSys '24*, `10.1145/3642968.3654817` | `responseCode=1` | Edge face-detection privacy peer |
