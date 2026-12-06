# Stage 8.8 — Performance & Model Trade-Offs Report

| Metric | YOLOv8n-PyTorch (`person-detector.pt`) | YOLOv8n-ONNX (`person-detector.onnx`) |
| :--- | :---: | :---: |
| **COCO128 AP@0.50 / mAP50–95** | `0.6360 / 0.4772` | `0.6497 / 0.4840` |
| **COCO128 Counting MAE / RMSE** | `0.586 / 1.466` | `0.570 / 1.417` |
| **COCO128 Mean Latency / FPS** | **`156.41 ms / 6.39 FPS`** | `303.81 ms / 3.29 FPS` |
| **Sample Video (`640x360`) FPS** | **`19.05–19.12 FPS`** | `5.96–6.30 FPS` |
| **Model Load Time / RSS Delta** | `296.3 ms / +289.2 MB` | **`58.0 ms / +72.1 MB`** |

**Recommended Deployment Configuration:** **`models/person-detector.pt` (PyTorch CPU) + `bytetrack.yaml`**, delivering **1.94×–3.1× higher FPS** than ONNX Runtime CPU on this Intel Core i7-1360P Windows workstation with virtually identical ground-truth accuracy.
