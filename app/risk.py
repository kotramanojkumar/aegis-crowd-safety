"""Transparent, configurable, temporal decision-support rules."""
from __future__ import annotations

from typing import Any


LEVELS = ("normal", "caution", "high", "critical")


def assess_zone(zone: dict[str, Any], current: dict[str, Any], history: list[dict[str, Any]]) -> dict[str, Any]:
    """Score a zone from sustained signals; never labels an event a stampede."""
    occupancy = max(0, int(current.get("occupancy", 0)))
    capacity = max(1, int(zone.get("capacity", 1)))
    raw_density = current.get("density")
    density = max(0.0, float(raw_density if raw_density is not None else 0.0))
    raw_in, raw_out, raw_stagnation = current.get("inflow"), current.get("outflow"), current.get("stagnation")
    in_rate = max(0.0, float(raw_in if raw_in is not None else 0.0))
    out_rate = max(0.0, float(raw_out if raw_out is not None else 0.0))
    stagnation = max(0.0, min(1.0, float(raw_stagnation if raw_stagnation is not None else 0.0)))
    density_caution = float(zone.get("density_caution", 1.2))
    density_high = float(zone.get("density_high", 2.0))
    density_critical = float(zone.get("density_critical", 3.0))
    occupancy_pct = occupancy / capacity * 100
    trend = 0.0
    if len(history) >= 2:
        oldest = max(1, int(history[0].get("occupancy", 0)))
        newest = int(history[-1].get("occupancy", 0))
        trend = max(-100.0, min(200.0, (newest - oldest) / oldest * 100))

    signals: list[dict[str, Any]] = []
    if density >= density_critical:
        signals.append({"key": "density", "label": "Critical density estimate", "value": f"{density:.1f} /m²", "weight": 4})
    elif density >= density_high:
        signals.append({"key": "density", "label": "High density estimate", "value": f"{density:.1f} /m²", "weight": 3})
    elif density >= density_caution:
        signals.append({"key": "density", "label": "Rising density estimate", "value": f"{density:.1f} /m²", "weight": 1})
    if occupancy_pct >= 100:
        signals.append({"key": "capacity", "label": "Approved capacity reached", "value": f"{occupancy_pct:.0f}%", "weight": 4})
    elif occupancy_pct >= 85:
        signals.append({"key": "capacity", "label": "Occupancy nearing capacity", "value": f"{occupancy_pct:.0f}%", "weight": 2})
    if len(history) >= 3 and trend >= 18:
        signals.append({"key": "trend", "label": "Sustained rapid accumulation", "value": f"+{trend:.0f}%", "weight": 2})
    if in_rate - out_rate >= 12:
        signals.append({"key": "flow", "label": "Entry rate exceeds exit rate", "value": f"+{in_rate-out_rate:.0f}/min", "weight": 2})
    if stagnation >= 0.65:
        signals.append({"key": "stagnation", "label": "Movement stagnation", "value": f"{stagnation:.0%}", "weight": 2})

    score = sum(s["weight"] for s in signals)
    if any(s["weight"] == 4 for s in signals) and score >= 6:
        level = "critical"
    elif score >= 5:
        level = "high"
    elif score >= 2:
        level = "caution"
    else:
        level = "normal"
    confidence = min(0.92, 0.35 + 0.1 * len(history) + 0.06 * len(signals))
    actions = {
        "normal": ["Continue routine monitoring."],
        "caution": ["Verify the affected feed and review the zone entry/exit balance."],
        "high": ["Dispatch a supervisor to verify conditions; assess approved flow controls."],
        "critical": ["Urgently verify the scene and activate the venue response protocol if confirmed."],
    }[level]
    return {
        "level": level, "score": score, "occupancy_pct": round(occupancy_pct, 1),
        "density": round(density, 2), "trend_pct": round(trend, 1),
        "confidence": round(confidence, 2), "signals": signals, "actions": actions,
        "disclaimer": "Decision-support estimate. Verify with a trained operator; not a stampede prediction.",
    }
