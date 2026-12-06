# Stage 10.2 — Systematic Literature Review

**Scope:** Peer-reviewed and foundational literature (2018–2025) across 6 research areas relevant to CrowdGuard AI, verified via web search. Only verified titles, authors, venues, and DOIs/arXiv IDs are recorded.

---

## Area A — Crowd Detection & Density Counting
1. **CrowdHuman: A Benchmark for Detecting Human in a Crowd** — Shuai Shao, Zijian Zhao, Boxun Li, Tete Xiao, Gang Yu, Xiangyu Zhang, Jian Sun (2018, arXiv preprint; Megvii). DOI: `10.48550/arXiv.1805.00123`. Establishes dense occluded pedestrian detection benchmark (~470K instances). *Relevance:* Highlights recall degradation under heavy occlusion; un-evaluated in CrowdGuard AI.
2. **CSRNet: Dilated Convolutional Neural Networks for Understanding Highly Congested Scenes** — Yuhong Li, Xiaofan Zhang, Deming Chen (2018, *IEEE/CVF CVPR*). DOI: `10.1109/CVPR.2018.00120`. VGG-16 + dilated conv density-map regression. *Relevance:* Primary baseline for dense crowd counting; infeasible for multi-stream real-time CPU deployment without GPU.
3. **Distribution Matching for Crowd Counting (DM-Count)** — Boyu Wang, Huidong Liu, Dimitris Samaras, Minh Hoai Nguyen (2020, *NeurIPS*). DOI: `10.48550/arXiv.2009.13077`. Optimal-transport density counting without Gaussian smoothing heuristics. *Relevance:* Modern density-map alternative if dense counting is added later.

## Area B — Multi-Object Tracking
4. **ByteTrack: Multi-Object Tracking by Associating Every Detection Box** — Yifu Zhang, Peize Sun, Yi Jiang, Dongdong Yu, Fucheng Weng, Zehuan Yuan, Ping Luo, Wenyu Liu, Xinggang Wang (2022, *ECCV*). DOI: `10.48550/arXiv.2110.06864`. Associates low-score detections without appearance Re-ID embeddings. *Relevance:* Directly used in CrowdGuard AI's live pipeline (`bytetrack.yaml`), avoiding biometric Re-ID feature extraction.

## Area C — Crowd Risk Assessment, Optical Flow & Counterflow
5. **Crowd behavior anomaly detection using correlation of optical flow magnitude** — Pallavi D. Chakole, Vishal R. Satpute, Naveen Cheggoju (2022, *Journal of Physics: Conference Series*, 2273, 012023). DOI: `10.1088/1742-6596/2273/1/012023`. Uses optical flow magnitude correlations to detect local flow deviations in crowds. *Relevance:* Supports CrowdGuard AI's `PerZoneMotionAnalyzer` (`flow_inconsistency`, `motion_anomaly`) without individual biometrics.
6. **A Review of Abnormal Crowd Behavior Recognition Technology Based on Computer Vision** — *Applied Sciences* (MDPI, 2024). Survey of spatiotemporal crowd-level turbulence, convergence, and counterflow risk scoring. *Relevance:* Contextualizes macro-flow risk features vs raw headcount thresholds.

## Area D — Privacy-Preserving Crowd Monitoring
7. **Privacy-Preserving Crowd-Monitoring Using Bloom Filters and Homomorphic Encryption** — Valeriu-Daniel Stanciu, Maarten van Steen, Ciprian Dobre, Andreas Peter (2021, *ACM EdgeSys '21*). DOI: `10.1145/3434770.3459735`. Edge processing with Bloom filters and homomorphic encryption to avoid exposing individual identities. *Relevance:* Contrasts cryptographic edge aggregation with CrowdGuard AI's RAM-only zero-persistence architecture.
8. **Cerberus: Privacy-Preserving Crowd Counting and Localisation using Face Detection in Edge Devices** — Justas Brazauskas, Chris Jensen, Matthew Danish, Ian Lewis, Richard Mortier (2024, *ACM EdgeSys '24*). DOI: `10.1145/3642968.3654817`. On-device edge analytics ensuring raw identifiable media does not leave edge hardware. *Relevance:* Closest edge-privacy architectural peer; CrowdGuard AI goes further by avoiding face detection altogether (body-box + optional blur).

## Area E & F — Short-Term Crowd Forecasting & Operational Coordination
9. **Dynamic Graph Convolutional Crowd Flow Prediction Model Based on Residual Network Structure** — *Applied Sciences* (MDPI, June 2023). DOI: `10.3390/app13127233`. Short-term crowd inflow/outflow forecasting vs LSTM baselines.
10. **A study on deep learning model based on global–local structure for crowd flow prediction** — *Scientific Reports* (Nature, June 2024). DOI: `10.1038/s41598-024-63310-6`. Global-local spatiotemporal crowd flow prediction vs classical sequential baselines.
11. **SE-MAConvLSTM: A deep learning framework for short-term traffic flow prediction...** — *PLOS ONE* (Dec 2024). DOI: `10.1371/journal.pone.0312601`.
12. **Animating the Crowd Mirage: A WiFi-Positioning-Based Crowd Mobility Digital Twin for Smart Campuses** — *ACM IMWUT* (Dec 2024). DOI: `10.1145/3699742`. Benchmarks short-term mobility forecasting against Historical Average (HA) and RNN/LSTM baselines.

**Limitation Note:** Full paywalled PDFs for subscription-only IEEE/ACM articles were not downloaded; bibliographic metadata, abstracts, and DOIs were verified via web search.
