# Stage 14.9 — Verified Literature and Citation Bibliography

**Date:** 2026-12-06  
**Verification Rule:** Only references with verified authors, full title, venue, year, and DOI/official source are retained. Incomplete Stage 10 entries (`#6`, `#9–#12` from `stage10_2`) were **excluded** rather than guessed.

---

## 1. Foundational Methods & Benchmarks (Directly Used or Contrasted)

1. **Farnebäck, G.** (2003). *Two-Frame Motion Estimation Based on Polynomial Expansion*. In *Image Analysis: 13th Scandinavian Conference (SCIA 2003)*, LNCS vol. 2749, pp. 363–370, Springer. DOI: `10.1007/3-540-45103-X_50`. Official source: Springer / DiVA. **Relevance:** Underlies `cv2.calcOpticalFlowFarneback` used in `vision/motion.py`. **Inspected:** Metadata & abstract verified via search; algorithm implemented via OpenCV.
2. **Shao, S., Zhao, Z., Li, B., Xiao, T., Yu, G., Zhang, X., Sun, J.** (2018). *CrowdHuman: A Benchmark for Detecting Human in a Crowd*. arXiv:1805.00123. DOI: `10.48550/arXiv.1805.00123`. Official source: arXiv. **Relevance:** Defines dense occluded pedestrian detection benchmark (un-evaluated limitation in CrowdGuard AI). **Inspected:** Metadata & abstract verified via search.
3. **Li, Y., Zhang, X., Chen, D.** (2018). *CSRNet: Dilated Convolutional Neural Networks for Understanding Highly Congested Scenes*. *IEEE/CVF CVPR*, pp. 1091–1100. DOI: `10.1109/CVPR.2018.00120`. Official source: IEEE Xplore / CVF. **Relevance:** Density-map counting baseline contrasted against CrowdGuard AI's CPU-only box detection. **Inspected:** Metadata & abstract verified via search.
4. **Wang, B., Liu, H., Samaras, D., Nguyen, M. H.** (2020). *Distribution Matching for Crowd Counting (DM-Count)*. *Advances in Neural Information Processing Systems (NeurIPS)*. DOI: `10.48550/arXiv.2009.13077`. Official source: NeurIPS / arXiv. **Relevance:** Modern density-map counting baseline for future dense-crowd extension. **Inspected:** Metadata & abstract verified via search.
5. **Zhang, Y., Sun, P., Jiang, Y., Yu, D., Weng, F., Yuan, Z., Luo, P., Liu, W., Wang, X.** (2022). *ByteTrack: Multi-Object Tracking by Associating Every Detection Box*. *ECCV 2022*. DOI: `10.48550/arXiv.2110.06864`. Official source: Springer / arXiv. **Relevance:** Directly used in `vision/pipeline.py` (`bytetrack.yaml`) for appearance-free, non-biometric tracking. **Inspected:** Metadata verified; integrated via Ultralytics.

## 2. Recent Related Work (2021–2024)

6. **Stanciu, V.-D., van Steen, M., Dobre, C., Peter, A.** (2021). *Privacy-Preserving Crowd-Monitoring Using Bloom Filters and Homomorphic Encryption*. *ACM EdgeSys '21*. DOI: `10.1145/3434770.3459735`. Official source: ACM Digital Library. **Relevance:** Contrasts cryptographic edge aggregation with CrowdGuard AI's RAM-only zero-persistence architecture. **Inspected:** Metadata & abstract verified via search (full paywalled PDF not downloaded).
7. **Chakole, P. D., Satpute, V. R., Cheggoju, N.** (2022). *Crowd behavior anomaly detection using correlation of optical flow magnitude*. *Journal of Physics: Conference Series*, 2273, 012023. DOI: `10.1088/1742-6596/2273/1/012023`. Official source: IOPscience. **Relevance:** Optical-flow magnitude anomaly baseline supporting `PerZoneMotionAnalyzer`. **Inspected:** Metadata & abstract verified via search.
8. **Brazauskas, J., Jensen, C., Danish, M., Lewis, I., Mortier, R.** (2024). *Cerberus: Privacy-Preserving Crowd Counting and Localisation using Face Detection in Edge Devices*. *ACM EdgeSys '24*. DOI: `10.1145/3642968.3654817`. Official source: ACM Digital Library. **Relevance:** Closest privacy-preserving peer; CrowdGuard AI avoids face detection altogether. **Inspected:** Metadata & abstract verified via search (full paywalled PDF not downloaded).
