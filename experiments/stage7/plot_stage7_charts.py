import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

fig_dir = Path("docs/figures")
fig_dir.mkdir(parents=True, exist_ok=True)

# 1. ATZRI Ablation Chart (from stage7_6_7_results.json)
d76 = json.loads(Path("experiments/stage7/stage7_6_7_results.json").read_text(encoding="utf-8"))
rows = [r for r in d76["atzri_ablation"] if r["scenario"] == "subcap_counterflow"]
labels = [r["configuration"].replace("_", "\n") for r in rows]
scores = [r["final_score"] for r in rows]
plt.figure(figsize=(9, 4.5))
bars = plt.bar(labels, scores, color=["#94a3b8", "#94a3b8", "#2563eb", "#64748b", "#f59e0b", "#16a34a"])
plt.axhline(50, color="#ef4444", linestyle="--", linewidth=1, label="HIGH Risk Threshold (50)")
plt.ylabel("ATZRI Score (0-100)")
plt.title("Stage 7.6 ATZRI Ablation — Sub-Capacity Counterflow Scenario (40% Occupancy)")
plt.ylim(0, 100)
plt.legend()
plt.tight_layout()
plt.savefig(fig_dir / "stage7_atzri_ablation.png", dpi=150)
plt.close()

# 2. Scalability Chart (from stage7_8_9_results.json)
d78 = json.loads(Path("experiments/stage7/stage7_8_9_results.json").read_text(encoding="utf-8"))
by_n = {}
for r in d78["scalability_trials"]:
    by_n.setdefault(r["streams"], []).append(r)
ns = sorted(by_n.keys())
agg_means = [sum(x["agg_fps"] for x in by_n[n]) / len(by_n[n]) for n in ns]
p95_means = [sum(x["p95_ms"] for x in by_n[n]) / len(by_n[n]) for n in ns]

fig, ax1 = plt.subplots(figsize=(8, 4.5))
ax1.plot(ns, agg_means, marker="o", color="#16a34a", linewidth=2, label="Aggregate FPS")
ax1.set_xlabel("Concurrent Camera Streams (N)")
ax1.set_ylabel("Aggregate FPS", color="#16a34a")
ax2 = ax1.twinx()
ax2.plot(ns, p95_means, marker="s", color="#dc2626", linewidth=2, label="p95 Inference Latency (ms)")
ax2.set_ylabel("p95 Inference Latency (ms)", color="#dc2626")
plt.title("Stage 7.8 Multi-Stream Scalability (Intel Core i7-1360P CPU, YOLOv8n)")
fig.tight_layout()
plt.savefig(fig_dir / "stage7_scalability_fps_latency.png", dpi=150)
plt.close()

# 3. Predictive AI Baselines Chart (from stage7_6_7_results.json)
pe = d76["predictive_eval"]
models = ["Predictive\nEngine", "Persistence\nBaseline", "5-Step\nMoving Avg"]
maes = [pe["predictive_engine"]["mae"], pe["persistence_baseline"]["mae"], pe["moving_avg_5_baseline"]["mae"]]
rmses = [pe["predictive_engine"]["rmse"], pe["persistence_baseline"]["rmse"], pe["moving_avg_5_baseline"]["rmse"]]
x = range(len(models))
plt.figure(figsize=(7, 4.2))
plt.bar([i - 0.18 for i in x], maes, width=0.35, label="MAE (persons)", color="#2563eb")
plt.bar([i + 0.18 for i in x], rmses, width=0.35, label="RMSE (persons)", color="#f59e0b")
plt.xticks(list(x), models)
plt.ylabel("Error (persons)")
plt.title("Stage 7.7 Predictive AI vs Simple Baselines (29 Held-Out Steps)")
plt.legend()
plt.tight_layout()
plt.savefig(fig_dir / "stage7_predictive_baselines.png", dpi=150)
plt.close()
print("CHARTS_GENERATED")
