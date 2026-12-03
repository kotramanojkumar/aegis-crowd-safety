# Patent Prior Art Comparison (CrowdGuard AI / ATZRI)

Searched via [Google Patents](https://patents.google.com/), [WIPO PATENTSCOPE](https://patentscope.wipo.int/), and [Espacenet](https://worldwide.espacenet.com/).
*Note: This is a preliminary technical prior-art comparison, not a formal legal freedom-to-operate or patentability opinion.*

## Identified Prior Art

| Publication / Patent # | Title & Assignee | Core Mechanism | Similarities to CrowdGuard AI | Key Differences |
|---|---|---|---|---|
| **US10133937B2** | *Crowd monitoring system* | Combines image appearance features (bounding boxes) and motion features (motion lines/flow) to estimate crowd density regardless of congestion. | Uses both person detection and motion/flow features. | Focuses on global density estimation; does not compute explainable per-polygon ATZRI temporal risk with hysteresis or restricted-zone episodes. |
| **US11248744B2** | *Monitoring device for safety zones* (Omron Europe BV) | Monitors physical safety zones and boundary sections for intrusion and proximity to hazardous areas. | Zone-boundary intrusion monitoring. | Hardware/industrial safety-curtain focus rather than multi-camera vision + adaptive temporal crowd risk scoring. |
| **US20260255175A1** | *AI-driven venue security using geofence zones* (IBM) | Wraps venues in nested geofence zones, tracks crowd density and clustering, triggers predictive security alerts. | Nested/per-zone density monitoring and tiered alerts. | Uses geofence clustering; CrowdGuard AI's ATZRI combines 7 explicit normalized indicators ($D, O, M, F, Z, E, P$) with detection reliability ($C$), per-zone optical flow isolation, and privacy-preserving temporary IDs without facial recognition. |

## Potential Differentiators to Investigate Further
1. **Isolated Per-Zone Optical Flow + Tracking Fusion:** Computing motion magnitude and flow inconsistency strictly within each polygon mask so activity in Zone A cannot contaminate Zone B's risk score.
2. **Explainable 7-Factor ATZRI Formula with Reliability Indicator $C$:** Explicitly separating missing-detection uncertainty ($C$) from zero-risk, with temporal smoothing and hysteresis to prevent alert flapping.
3. **Privacy-By-Default Architecture:** Local-first SQLite/FastAPI pipeline using non-biometric ByteTrack IDs and optional head-region blurring.
