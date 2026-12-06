"""Stage 5.3: Advanced crowd intelligence, surge/flow-collapse, dwell flicker, and scene-event tests."""
from __future__ import annotations

from vision.analytics import CrowdAnalyticsEngine, TripwireConfig, ZoneConfig, detect_scene_events


def test_stage53_crowd_surge_dwell_grace_and_scene_events():
    eng = CrowdAnalyticsEngine()
    z = ZoneConfig(
        id="z1",
        name="North Gate",
        zone_type="restricted",
        polygon_norm=[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
        area_sqm=20.0,
        max_occupancy=10,
        density_limit=3.0,
        dwell_limit_sec=60,
        is_calibrated=True,
    )
    tw = TripwireConfig(id="tw1", name="Gate Line", line_norm=[[0.0, 0.5], [1.0, 0.5]], direction_vec=[0.0, -1.0])

    # Frame 1: 1 person
    zm1, tm1 = eng.evaluate([(1, 0.5, 0.6)], [z], [tw], now=100.0)
    assert zm1[0].capacity_utilization == 0.1
    assert tm1[0].imbalance == 0

    # Frame 2: brief 0.5s flicker (track 1 disappears) must NOT reset dwell enter timestamp
    eng.evaluate([], [z], [tw], now=100.5)
    zm3, _ = eng.evaluate([(1, 0.5, 0.6)], [z], [tw], now=101.0)
    assert zm3[0].max_dwell_sec >= 0.9

    # Frame 4: sudden surge to 6 people within 1.5s
    tracks_surge = [(i, 0.4 + 0.05 * i, 0.5) for i in range(1, 7)]
    zm4, _ = eng.evaluate(tracks_surge, [z], [tw], now=101.5)
    assert zm4[0].occupancy == 6
    assert zm4[0].capacity_utilization == 0.6
    assert zm4[0].density_trend == "rising"
    assert zm4[0].crowd_surge_detected is True

    events = detect_scene_events(zm4, camera_id="cam-1")
    etypes = {e["event_type"] for e in events}
    assert "crowd_surge" in etypes
    assert "restricted_zone_occupancy" in etypes
    for ev in events:
        assert ev["confidence_type"] == "heuristic_evidence_score"
        assert ev["supporting_signals"]
        assert ev["thresholds_crossed"]
        assert ev["recommended_action"]
