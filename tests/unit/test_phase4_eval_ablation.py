"""Unit tests for Phase 4 reproducible evaluation & ablation harness."""

from __future__ import annotations

import json

from eval.phase4_ablation import (
    format_markdown_summary,
    main,
    run_phase4_ablations,
)


def test_run_phase4_ablations_is_deterministic() -> None:
    report_a = run_phase4_ablations(seed=42)
    report_b = run_phase4_ablations(seed=42)
    assert report_a == report_b


def test_outputs_explicitly_mark_simulated_and_unverified_field_accuracy() -> None:
    report = run_phase4_ablations(seed=42)

    assert report["is_simulated"] is True
    assert report["real_field_accuracy_status"] == "NOT VERIFIED"
    assert "NOT VERIFIED" in report["field_verification_note"]

    ab1 = report["ablation_1_occupancy_drift"]
    assert ab1["is_simulated"] is True
    for dur in ("short", "medium", "long"):
        assert ab1["durations"][dur]["is_simulated"] is True

    ab2 = report["ablation_2_regime_switching"]
    assert ab2["is_simulated"] is True

    md = format_markdown_summary(report)
    assert "is_simulated=True" in md or "`True`" in md
    assert "NOT VERIFIED" in md


def test_hybrid_kalman_reduces_long_duration_drift_rmse_vs_tracking_only() -> None:
    report = run_phase4_ablations(seed=42)
    long_metrics = report["ablation_1_occupancy_drift"]["durations"]["long"]

    tracking = long_metrics["tracking_only"]
    hybrid = long_metrics["hybrid_kalman"]

    assert hybrid["rmse"] < tracking["rmse"]
    assert hybrid["final_drift"] < tracking["final_drift"]
    assert hybrid["ci_95_coverage"] >= 0.85


def test_regime_switching_saves_compute_and_records_transitions() -> None:
    report = run_phase4_ablations(seed=42)
    ab2 = report["ablation_2_regime_switching"]

    adaptive = ab2["adaptive_regime"]
    fixed = ab2["fixed_dense"]

    assert adaptive["transition_count"] >= 2
    assert adaptive["compute_units"] < fixed["compute_units"]
    assert adaptive["compute_units_saved"] > 0.0
    assert adaptive["compute_savings_pct"] > 0.0


def test_cli_json_output_is_valid(capsys) -> None:
    exit_code = main(["--seed", "42", "--format", "json"])
    assert exit_code == 0

    captured = capsys.readouterr()
    parsed = json.loads(captured.out)
    assert parsed["is_simulated"] is True
    assert parsed["seed"] == 42
    assert parsed["real_field_accuracy_status"] == "NOT VERIFIED"
