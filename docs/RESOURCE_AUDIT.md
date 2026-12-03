# CrowdGuard AI — Complete Research Resource Audit

Every resource from Section 4 is audited below without silent omissions. No large datasets were automatically downloaded, and no incompatible frameworks were installed into `.venv`.

---

## A. Research Papers & Industry References

| # | Name & URL | Type | Purpose & Relevance | Access / License / Decision |
|---|---|---|---|---|
| 1 | **Deep Crowd Anomaly Detection: State-of-the-Art, Challenges, and Future Research Directions** — [Springer](https://link.springer.com/article/10.1007/s10462-024-11092-8) | Survey Paper (*Artificial Intelligence Review*, Md. Haidar Sharif et al.) | Taxonomy of deep crowd anomaly detection, open challenges (occlusion, lighting, cross-scene generalization, scarce anomaly labels). | **Integrate (Literature):** Paywalled/abstract-accessible; used for methodology framing and gap analysis. |
| 2 | **IndoorCrowd: A Multi-Scene Dataset for Human Detection, Segmentation, and Tracking** — [CVPRW 2026](https://openaccess.thecvf.com/content/CVPR2026W/DataCV/html/Nae_IndoorCrowd_A_Multi-Scene_Dataset_for_Human_Detection_Segmentation_and_Tracking_CVPRW_2026_paper.html) | Workshop Paper & Dataset (Sebastian-Ion Nae et al., `arXiv:2604.02032`, HF `sebnae/IndoorCrowd`) | Multi-scene indoor detection, segmentation, and MOT tracking with pre-blurred faces. | **Optional (Non-commercial Research Only):** License explicitly prohibits surveillance & re-identification; suitable only for offline academic evaluation, not commercial deployment. |
| 3 | **ByteTrack: Multi-Object Tracking by Associating Every Detection Box** — [arXiv:2110.06864](https://arxiv.org/abs/2110.06864) | Research Paper | Two-stage association (high + low confidence boxes) for temporary track IDs without appearance Re-ID embeddings. | **Integrated:** Core tracker (`bytetrack.yaml` via Ultralytics) — privacy-preserving since it avoids biometric Re-ID. |
| 4 | **Single-Image Crowd Counting via Multi-Column Convolutional Neural Network (MCNN)** — [CVPR 2016](https://openaccess.thecvf.com/content_cvpr_2016/html/Zhang_Single-Image_Crowd_Counting_CVPR_2016_paper.html) | Research Paper (Zhang et al.) | Density-map estimation for ultra-dense crowds where individual bounding boxes fail (>50–100 people). | **Optional (Future / Dense Mode):** Explains individual-detection ceiling and motivates density-map mode. |
| 5 | **Smarter, More Connected Engineering Solutions Ahead for HTX** — [HTX](https://www.htx.gov.sg/whats-happening/all-news---events/all-news/2026/smarter-more-connected-engineering-solutions-ahead-for-htx) | Industry Reference (non-peer-reviewed) | Public-safety systems integration context. | **Integrate (Context only):** Treated strictly as industry context, not scientific evidence. |

---

## B. Datasets

| # | Dataset & URL | Structure & Labels | Suitability & License | Decision & Reason |
|---|---|---|---|---|
| 1 | **IndoorCrowd** — [CVPRW 2026](https://openaccess.thecvf.com/content/CVPR2026W/DataCV/html/Nae_IndoorCrowd_A_Multi-Scene_Dataset_for_Human_Detection_Segmentation_and_Tracking_CVPRW_2026_paper.html) | Detection, segmentation, MOT format (`sebnae/IndoorCrowd` on HF). No restricted/danger zone labels. | Non-commercial research only; surveillance & re-ID prohibited. | **Optional:** Use via adapter for offline indoor tracking evaluation only. |
| 2 | **ShanghaiTech Campus** — [GitHub](https://github.com/desenzhou/ShanghaiTechDataset) | Part A (482 internet crowd images) & Part B (716 street images); head-point `.mat` annotations. | Academic research; no zone/motion/anomaly labels. | **Optional:** Density-counting evaluation only via point-annotation adapter. |
| 3 | **UCF-QNRF** — [CRCV UCF](https://www.crcv.ucf.edu/research/data-sets/ucf-qnrf/) | 1,535 high-res dense crowd images with head-point annotations. | Academic research; registration/download required; no video/zone labels. | **Excluded from auto-download:** Large static-image dataset; optional offline density benchmark. |
| 4 | **UCF-Crime** — [CRCV UCF](https://www.crcv.ucf.edu/projects/real-world/) | 1,900 untrimmed surveillance videos (13 anomaly classes + Normal); video-level & temporal test annotations. | Academic research; contains violent/crime clips, no polygon zone labels. | **Optional:** Use video-level splits only for abnormal-motion/event benchmarks. |
| 5 | **CUHK Avenue** — [CUHK](http://www.cse.cuhk.edu.hk/leojia/projects/detectabnormal/dataset.html) | 16 training + 21 testing street-corridor videos; pixel-level anomaly masks. | Academic research; single outdoor/corridor scene; no restricted-zone labels. | **Optional:** Good match for abnormal motion / loitering / wrong-direction testing via adapter. |
| 6 | **UCSD Pedestrian** — [UCSD SVCL](http://www.svcl.ucsd.edu/projects/anomaly/dataset.htm) | Ped1 & Ped2 overhead walkway clips; frame/pixel anomaly masks. | Academic research; grayscale low-res; no polygon zone labels. | **Optional:** Lightweight anomaly baseline testing via adapter. |
| 7 | **MOTChallenge** — [motchallenge.net](https://motchallenge.net/) | MOT17 / MOT20 pedestrian sequences with bounding boxes & track IDs. | Academic benchmark; no restricted-zone or risk labels. | **Optional:** Standard MOTA/IDF1/ID-switch tracking evaluation via `py-motmetrics`. |

---

## C. Computer Vision & AI Repositories

| # | Repository & URL | Purpose | Compatibility & License | Decision |
|---|---|---|---|---|
| 1 | **Ultralytics YOLO** — [GitHub](https://github.com/ultralytics/ultralytics) / [Docs](https://docs.ultralytics.com/) | Person detection (`class=0`) + built-in ByteTrack. | AGPL-3.0 / Enterprise; already installed (`8.4.185`). | **Integrated:** Primary detector (`models/person-detector.pt`). |
| 2 | **OpenCV** — [GitHub](https://github.com/opencv/opencv) / [Docs](https://docs.opencv.org/) | USB/RTSP/file capture, Farneback optical flow, polygon masks, JPEG encoding. | Apache-2.0; already installed (`4.14.0.94`). | **Integrated:** Core video & per-zone optical-flow engine. |
| 3 | **ByteTrack** — [GitHub](https://github.com/FoundationVision/ByteTrack) | Multi-object tracking algorithm. | MIT; integrated via Ultralytics `tracker="bytetrack.yaml"`. | **Integrated:** No duplicate standalone install needed. |
| 4 | **BoT-SORT** — [GitHub](https://github.com/NirAharon/BoT-SORT) | Alternative tracker with camera-motion compensation. | MIT; supported via Ultralytics `tracker="botsort.yaml"`. | **Optional:** Available for tracking ablation without extra deps. |
| 5 | **YOLOX** — [GitHub](https://github.com/Megvii-BaseDetection/YOLOX) | Alternative detector architecture. | Apache-2.0; separate dependency tree (`mmcv`/`thop` conflicts). | **Excluded from main `.venv`:** Use isolated env only if needed. |
| 6 | **MMTracking** — [GitHub](https://github.com/open-mmlab/mmtracking) | OpenMMLab tracking framework. | Apache-2.0; heavy `mmcv`/`mmdet` version pins conflict with PyTorch 2.14. | **Excluded from main `.venv`:** Incompatible with current `.venv` PyTorch; keep isolated. |

---

## D. Development Tools

| Tool & URL | Decision & Reason |
|---|---|
| **Python 3.14** ([python.org](https://www.python.org/downloads/)) | **Integrated** (host runtime). |
| **PyTorch 2.14** ([pytorch.org](https://pytorch.org/)) | **Integrated** (CPU-compatible, GPU optional). |
| **FastAPI** ([fastapi.tiangolo.com](https://fastapi.tiangolo.com/)) | **Integrated** (primary backend + WebSocket + OpenAPI). |
| **React + Vite + TypeScript** (existing `/frontend`) | **Integrated** (primary UI; **Streamlit** excluded to avoid duplicate frontend frameworks). |
| **Plotly** ([plotly.com](https://plotly.com/python/)) | **Optional** (offline experiment plots if needed; frontend uses lightweight SVG charts). |
| **CVAT** ([github.com/cvat-ai/cvat](https://github.com/cvat-ai/cvat)) / **Roboflow** ([roboflow.com](https://roboflow.com/)) | **Optional** (external annotation tools; not required at runtime). |
| **Scikit-learn** ([scikit-learn.org](https://scikit-learn.org/stable/)) | **Optional** (metrics/calibration experiments). |
| **py-motmetrics** ([github.com/cheind/py-motmetrics](https://github.com/cheind/py-motmetrics)) / **TrackEval** ([github.com/JonathonLuiten/TrackEval](https://github.com/JonathonLuiten/TrackEval)) | **Optional** (offline MOT evaluation scripts). |
| **TensorBoard** ([tensorflow.org/tensorboard](https://www.tensorflow.org/tensorboard)) / **Weights & Biases** ([wandb.ai](https://wandb.ai/site)) | **Optional / Disabled by default** (zero cloud account required). |
