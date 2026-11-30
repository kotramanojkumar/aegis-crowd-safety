# Camera Calibration, ROI, Tripwire & Danger-Zone Guide

Aegis Crowd Safety computes physical crowd density (`persons/m²`), Fruin Level of Service (LoS), and danger-zone intrusions on a **calibrated metric ground plane** using [`edge/fusion/homography.py`](./edge/fusion/homography.py), [`edge/tracking/bytetrack.py`](./edge/tracking/bytetrack.py), [`edge/fusion/danger_zones.py`](./edge/fusion/danger_zones.py), and [`backend/routes/calibration.py`](./backend/routes/calibration.py).

---

## 1. Camera Placement Guidelines

- **Elevated Oblique Views**: Mount cameras at elevated angles overlooking walkways, ghat steps, or entry/exit choke points so person foot-points (bottom-center of bounding boxes) are visible on the ground plane.
- **Avoid Extreme Glare & Occlusion**: Position cameras away from direct specular water glare, backlighting, or overhead canopies/umbrellas that obscure foot-points.
- **Planar Coverage**: Choose a field of view where the monitored crowd zone approximates a flat ground plane.

---

## 2. Ground-Plane Point Selection

Homography calibration requires **at least 4 non-collinear correspondence pairs** mapping image pixel coordinates `(image_x, image_y)` to metric ground-plane coordinates `(ground_x_m, ground_y_m)` in meters:

- Select well-spread landmark points on the ground (e.g., tile corners, painted floor markers, step edges) rather than elevated objects like railings or poles.
- Ensure no three points are collinear; `HomographyCalibrator.calibrate()` and `_compute_homography_matrix()` reject collinear or singular point sets (`HTTP 422 Unprocessable Content`).

---

## 3. Homography Calibration (`HomographyCalibrator` & `CalibrationModal`)

1. **Dashboard UI**: Open `CalibrationModal` (`dashboard/src/components/CalibrationModal.tsx`) for the target camera and enter `>= 4` `(image_x, image_y, ground_x_m, ground_y_m)` point pairs.
2. **Backend API**: Submits to:
   - `POST /api/v1/cameras/{camera_id}/calibrate` (restricted to `admin` and `supervisor`)
   - `GET /api/v1/cameras/{camera_id}/calibration` (returns `is_calibrated` and the 3×3 `homography_matrix`)
3. **Projection Math**: `HomographyCalibrator.project_point(u, v)` computes `H · [u, v, 1]ᵀ`, divides by `w` (with an infinity guard `abs(w) < 1e-9`), and outputs `(x_m, y_m)`.

---

## 4. ROI Setup & Shoelace Polygon Area

- Define a Region of Interest (ROI) polygon in image coordinates or ground coordinates.
- `HomographyCalibrator.polygon_area_m2(image_polygon)` projects the image polygon vertices (`>= 3` vertices) onto the ground plane and computes metric area (`m²`) using the 2D **Shoelace formula** (`shoelace_area()`).

---

## 5. Tripwire Configuration (`TripwireCounter`)

[`edge/tracking/bytetrack.py`](./edge/tracking/bytetrack.py) implements `TripwireCounter` for signed entry/exit flow counting:

- **Foot-Point Extraction**: Uses bottom-center of each tracked bounding box: `((x1 + x2) / 2, y2)`.
- **Signed Crossing Direction**: Uses the 2D cross-product `(a − origin) × (b − origin)` against the configured tripwire line segment to classify crossings as `in_delta` or `out_delta`.
- **Per-Track Deduplication**: Each ephemeral `track_id` is counted at most once per tripwire lifecycle (`_counted_track_ids`).

---

## 6. Danger-Zone Polygon Setup (`DangerZoneMonitor`)

[`edge/fusion/danger_zones.py`](./edge/fusion/danger_zones.py) monitors calibrated ground-plane polygons (`DangerZoneConfig`):

- **Supported Zone Types**: `restricted`, `danger`, `water_edge` (`danger` and `water_edge` emit `critical` severity; `restricted` emits `warning`).
- **Foot-Point Intrusion**: Ray-casting `point_in_polygon()` test on projected `(x_m, y_m)` coordinates (never raw camera GPS).
- **Dwell-Time Debounce**: Default **`dwell_seconds = 2.0` s** — a track must remain inside the polygon for at least 2 seconds before emitting a `DangerZoneAlert`.
- **Per-Zone Cooldown**: Default **`cooldown_seconds = 30.0` s** — prevents alert flooding for the same zone.
- **Water-Edge Density Fallback**: Emits `water_edge_density` alerts when calibrated density in a `water_edge` zone exceeds **`water_density_threshold = 0.72` p/m²**.

---

## 7. Density Measurement & `is_calibrated` Guard

- `HomographyCalibrator.estimate_density_p_m2(count, area_m2)` computes `count / area_m2` (`persons/m²`).
- **`is_calibrated` Guard**: Uncalibrated cameras **cannot** report calibrated physical density. Calling `estimate_density_p_m2`, `project_point`, or `polygon_area_m2` when `is_calibrated == False` raises a `RuntimeError`.

---

## 8. Fruin Level of Service (LoS A–F) Table

`fruin_level_of_service(density_p_m2)` in [`edge/fusion/homography.py`](./edge/fusion/homography.py) classifies density into Fruin (1971) Levels of Service:

| LoS | Density (`persons/m²`) | Operational Interpretation |
| :---: | :--- | :--- |
| **A** | `< 0.31` | Free flow; pedestrians move freely without conflicts. |
| **B** | `0.31 – 0.43` | Minor conflicts; normal walking speed maintained. |
| **C** | `0.43 – 0.72` | Restricted flow; speed selection constrained (`RegimeAdaptiveController` `θ_low = 0.43`). |
| **D** | `0.72 – 1.08` | Crowded; crossing/reverse flow severely restricted (`θ_high = 0.72`, water-edge threshold). |
| **E** | `1.08 – 2.17` | Capacity / unstable flow; shuffling and bottleneck risk. |
| **F** | `≥ 2.17` | Breakdown / crush risk; critical density regime. |

---

## 9. Validation & Recalibration

- Verify projected ground coordinates against known physical distances (e.g., 1 m–5 m floor tape or step widths).
- Recalibrate immediately if a camera mount shifts, focal length/zoom changes, or a phone camera is repositioned.

---

## 10. Calibration Limitations

- **Manual Per-Camera Calibration**: Operators must manually supply `>= 4` correspondence points for each camera; automated self-calibration is not implemented.
- **Planar Ground Assumption**: Single 3×3 homography assumes a flat ground plane; steep multi-level ghat staircases introduce projective distortion across elevation changes.
- **No Cross-Camera Stitching**: Density and occupancy are computed per camera/zone without automated multi-camera homography stitching.
