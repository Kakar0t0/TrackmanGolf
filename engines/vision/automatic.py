"""Conditional estimates from a single lateral view, never a recovered 3D pose."""

from math import atan2, degrees, hypot

import numpy as np

from .tracking import Candidate, fit_track

VERSION = "lateral-ball/1.0"
DIAMETER_M = 0.04267
SIDE_VIEW = "Téléphone fixe, de niveau et de côté. La balle reste à profondeur presque constante."
SCALE = "Diamètre supposé de 42,67 mm, échelle locale au repos, distorsion non corrigée."


def estimate_clock(metadata: dict, pts: np.ndarray) -> tuple[np.ndarray, str, str] | None:
    """Return a conditional clock. Never promote it to attested capture timestamps."""
    if (metadata.get("timing_error") or metadata.get("editing_indicated") or metadata.get("repeated_pictures")
            or len(pts) < 4 or not np.isfinite(pts).all()):
        return None
    rate = metadata.get("presentation_fps")
    configured = metadata.get("capture_rate_hint")
    if not rate or not 1 <= rate <= 1000:
        return None
    periods = np.diff(pts) * rate
    if np.any((periods < 0.9) | (periods > 3.1) | (abs(periods - np.round(periods)) > 0.1)):
        return None
    # Uniform slow-motion export is only a hypothesis for integer ratios from an original device file.
    if configured and configured > rate * 1.05:
        ratio = configured / rate
        if (metadata.get("processing_indicated") or metadata.get("variable_frame_rate")
                or not 2 <= round(ratio) <= 16 or abs(ratio / round(ratio) - 1) > 0.01
                or np.max(abs(periods - 1)) > 0.03):
            return None
        return (np.arange(len(pts)) / configured, "configured_slow",
                "Ralenti uniforme supposé, cadence configurée par le téléphone et une image par acquisition.")
    if metadata.get("slow_motion_indicated") or metadata.get("capture_rate_discrepancy"):
        return None
    if configured:
        if abs(configured / rate - 1) > 0.02:
            return None
        return (pts - pts[0], "configured_native",
                "Cadence configurée cohérente avec les intervalles vidéo, acquisition en temps réel supposée.")
    if (rate >= 99 and metadata.get("camera_identified") and not metadata.get("processing_indicated")
            and all(value and abs(value / rate - 1) < 0.02
                    for value in (metadata.get("nominal_fps"), metadata.get("stream_fps")))):
        return (pts - pts[0], "camera_high_rate",
                "Caméra identifiée et hautes cadences concordantes. Chronologie native supposée.")
    return None


def _direction(offsets: np.ndarray, diameter: float) -> tuple[float, float] | None:
    """Angle in the image is independent of the frame rate and of metric scale."""
    if len(offsets) < 3 or np.linalg.norm(offsets[-1]) < 3 * diameter:
        return None
    x, y = offsets.T
    if np.any(np.diff(x) <= 0) or x[-1] < 2 * diameter:
        return None
    angle = atan2(float(x @ y), float(x @ x))
    residual = float(np.sqrt(np.mean((x * np.sin(angle) - y * np.cos(angle)) ** 2)))
    if not -5 <= degrees(angle) <= 65 or residual > 0.4 * diameter:
        return None
    return degrees(angle), degrees(atan2(max(1, residual), np.linalg.norm(offsets[-1])))


def estimate_launch(vision: dict) -> dict:
    """Augment a pixel observation without replacing the detected centers or the PTS."""
    trace = vision.get("observed")
    quality = vision["quality"]
    if not trace or vision.get("launch") or quality.get("projected"):
        return vision
    auto = {"version": VERSION, "assumptions": [SIDE_VIEW], "ball_diameter_m": DIAMETER_M}
    vision["automatic"] = auto
    issues = vision["measurement_issues"]

    def partial(code: str, message: str) -> dict:
        auto["reason_code"] = code
        issues.insert(0, {"code": code, "message": message})
        return vision

    if quality.get("unstable"):
        return partial("camera_moving", "Le téléphone bouge. Posez-le sur un support stable et filmez de côté.")
    frames = vision["frames"]
    moving = [frame for frame in frames if frame["accepted"]][:6]
    if len(moving) < 3 or trace["departure_frame"] is None:
        return partial("few_points", "La balle est visible sur trop peu d’images. Filmez au ralenti, de côté.")
    offsets = np.array([frame["point_px"] for frame in moving]) - trace["start_px"]
    sign = 1 if offsets[-1, 0] >= 0 else -1
    offsets *= [sign, -1]
    direction = _direction(offsets, trace["diameter_px"])
    if direction is None:
        return partial("view_unsuitable", "L’angle de vue ne permet pas de suivre le départ. Filmez de côté, téléphone à plat.")
    auto.update(angle_deg=direction[0], angle_uncertainty_deg=direction[1], target_right=sign == 1)
    profile = trace.get("profile")
    if not profile:
        return partial("scale_unreliable", "La balle est trop petite ou floue pour estimer les distances. Rapprochez le téléphone.")
    diameter = profile["diameter_px"]
    widths = np.array([item["span_px"] for item in moving])
    if (np.max(abs(widths / diameter - 1)) > 0.55
            or np.ptp(widths) > 0.40 * diameter):
        return partial("scale_changes", "La taille de la balle varie trop. Placez le téléphone de côté, face à la balle.")
    scale = DIAMETER_M / diameter
    scale_error = scale * profile["diameter_uncertainty_px"] / diameter
    auto.update(scale_m_per_px=scale, scale_uncertainty_m_per_px=scale_error)
    auto["assumptions"].append(SCALE)
    issues[:] = [issue for issue in issues if issue["code"] != "calibration_required"]
    if frames[0]["t_s"] is not None:
        times = np.array([frame["t_s"] for frame in frames])
        auto["clock"] = vision["metadata"]["timing_source"]
        auto["assumptions"].append("Temps de capture déclaré pour cette vidéo.")
    else:
        clock = estimate_clock(vision["metadata"], np.asarray([frame["pts_s"] for frame in frames], dtype=float))
        if clock is None:
            return partial("clock_unknown", "La cadence de capture est incertaine. Utilisez la vidéo d’origine du téléphone, sans montage.")
        times, source, assumption = clock
        auto.update(clock=source, estimated_fps=float(1 / np.median(np.diff(times))))
        auto["assumptions"].append(assumption)
        for frame, time in zip(frames, times, strict=True):
            frame["estimated_t_s"] = float(time)
        issues[:] = [issue for issue in issues if issue["code"] != "timing_required"]
    if len(moving) < 4 or np.median(np.diff(times)) > 1 / 50:
        return partial("few_points", "La cadence de capture est insuffisante pour estimer la vitesse. Filmez au ralenti.")
    # Fit a short tangent using the same residual, gravity and departure checks as calibrated tracking.
    samples = [(item["index"], Candidate(tuple(item["point_px"]), offset * scale, 0.0))
               for item, offset in zip(moving, offsets, strict=True)]
    working = [{"t_s": float(t), "point_m": None, "residual_m": None} for t in times]
    model = {"ball_diameter_mm": DIAMETER_M * 1000, "pose_rmse_px": None, "reprojection_rmse_px": None,
             "quality": {"annotation_floor_px": 1 / profile["search_factor"]}}
    launch, fit = fit_track(working, samples, trace["departure_frame"], scale, model)
    if (not launch or launch["speed_uncertainty_m_s"] > 0.12 * launch["speed_m_s"]
            or abs(launch["angle_deg"] - direction[0]) > 4 or launch["angle_deg"] <= 0):
        return partial("fit_uncertain", "Le départ est trop incertain pour simuler le vol. Filmez de côté avec plus de lumière.")
    launch["speed_uncertainty_m_s"] = hypot(launch["speed_uncertainty_m_s"],
                                             launch["speed_m_s"] * scale_error / scale)
    for index, _ in samples:
        sample = working[index]
        frames[index].update(point_m=sample["point_m"], residual_m=sample["residual_m"],
                             fit_accepted=sample["accepted"])
    auto.update(fit_frames=fit["usable_frames"], fit_model=fit["fit_model"])
    quality.update(fit_rmse_m=fit["fit_rmse_m"], indicator="limited", timing_interval_s=fit["timing_interval_s"])
    vision["launch"] = launch
    return vision
