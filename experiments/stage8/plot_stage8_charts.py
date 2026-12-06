import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

fig_dir = Path("docs/figures")
fig_dir.mkdir(parents=True, exist_ok=True)

# 1. COCO128 Detection Stratified by Density (from stage8_2_4_8_coco128_results.json)
d82 = json.loads(Path("experiments/stage8/stage8_2_4_8_coco128_results.json").read_text(encoding="utf-8"))
pt_d = d82["pytorch"]["by_density_iou50"]
on_d = d82["onnx"]["by_density_iou50"]
cats = ["Low (1-3 GT)", "Medium/Dense (4+ GT)", "Overall"]
pt_ap = [pt_d["low_1_3"]["ap"], pt_d["medium_4plus"]["ap"], d82["pytorch"]["detection_iou50"]["ap"]]
on_ap = [on_d["low_1_3"]["ap"], on_d["medium_4plus"]["ap"], d82["onnx"]["detection_iou50"]["ap"]]

x = range(len(cats))
plt.figure(figsize=(7.5, 4.2))
plt.bar([i - 0.18 for i in x], pt_ap, width=0.35, label="YOLOv8n-PyTorch (6.39 FPS)", color="#2563eb")
plt.bar([i + 0.18 for i in x], on_ap, width=0.35, label="YOLOv8n-ONNX (3.29 FPS)", color="#f59e0b")
plt.xticks(list(x), cats)
plt.ylim(0, 1.0)
plt.ylabel("AP@0.50 (COCO128 Person)")
plt.title("Stage 8.2 Ground-Truth Detection AP@0.50 by Crowd Density")
plt.legend()
plt.tight_layout()
plt.savefig(fig_dir / "stage8_coco128_detection_ap.png", dpi=150)
plt.close()

# 2. Predictive AI Horizon Comparison (from stage8_6_7_results.json)
d86 = json.loads(Path("experiments/stage8/stage8_6_7_results.json").read_text(encoding="utf-8"))["predictive"]["horizons"]
hs = ["1", "3", "5"]
plt.figure(figsize=(8, 4.2))
plt.plot([1, 3, 5], [d86[h]["predictive_engine"]["mae"] for h in hs], marker="o", label="PredictiveCongestionEngine", color="#dc2626")
plt.plot([1, 3, 5], [d86[h]["persistence"]["mae"] for h in hs], marker="s", label="Persistence Baseline", color="#64748b")
plt.plot([1, 3, 5], [d86[h]["moving_avg_5"]["mae"] for h in hs], marker="^", label="5-Step Moving Average", color="#f59e0b")
plt.plot([1, 3, 5], [d86[h]["linear_trend_10"]["mae"] for h in hs], marker="D", label="10-Step Linear Trend", color="#16a34a")
plt.xticks([1, 3, 5], ["1 min (2 steps)", "3 min (5 steps)", "5 min (8 steps)"])
plt.ylabel("Held-Out MAE (persons)")
plt.title("Stage 8.6 Horizon-Specific Forecast MAE (152 Held-Out Steps)")
plt.legend()
plt.tight_layout()
plt.savefig(fig_dir / "stage8_predictive_horizons.png", dpi=150)
plt.close()

# 3. 5-Trial Statistical Distribution (from stage8_6_7_results.json)
ss = json.loads(Path("experiments/stage8/stage8_6_7_results.json").read_text(encoding="utf-8"))["stat_summary"]
ns = [1, 2, 4]
means = [ss[f"N={n}"]["agg_fps_mean"] for n in ns]
stds = [ss[f"N={n}"]["agg_fps_std"] for n in ns]
plt.figure(figsize=(6.8, 4.0))
plt.bar([str(n) for n in ns], means, yerr=stds, capsize=6, color="#0ea5e9")
plt.xlabel("Concurrent Streams (N)")
plt.ylabel("Aggregate FPS (Mean +/- SD, n=5 trials)")
plt.title("Stage 8.7 Multi-Trial Aggregate Throughput Stability")
plt.tight_layout()
plt.savefig(fig_dir / "stage8_stat_trials_fps.png", dpi=150)
plt.close()
print("STAGE8_CHARTS_OK")
