"""Observe ball motion first, then estimate launch when geometry and timing are available."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Callable

import numpy as np

from . import VisionError
from .automatic import estimate_launch
from .calibration import pixels_to_plane
from .media import Video, check_cancelled, iter_frames, probe_video
from .pixels import PIXEL_VERSION, annotate_trace, track_pixels
from .tracking import Candidate, Foreground, departure_events, find_track, fit_track, geometry

VERSION = "planar-launch/1.0"
DETECTION_MODES = {"background", "interframe", "hybrid"}


def _update_progress(progress: Callable[[float], None] | None, fraction: float) -> None:
    if progress is not None:
        progress(fraction)


def _calibration(calibration: dict) -> None:
    if not isinstance(calibration, dict) or not calibration.get("quality", {}).get("valid"):
        raise VisionError("Une calibration valide du plan latéral est nécessaire.")


def _result(frame_data: list[dict], metadata: dict, method: str, launch: dict | None,
            quality: dict, reason_code: str | None, reason: str | None, *,
            observed: dict | None = None, version: str = VERSION) -> dict:
    return {
        "status": "ok" if launch is not None or observed is not None else "insufficient_data",
        "reason": reason,
        "reason_code": reason_code,
        "metadata": metadata,
        "quality": quality,
        "launch": launch,
        "observed": observed,
        "frames": frame_data,
        "method": method,
        "version": version,
    }


def measurement_issues(metadata: dict, calibration: dict | None) -> list[dict]:
    issues = []
    if calibration is None:
        issues.append({
            "code": "calibration_required",
            "message": "Une calibration du plan de frappe est nécessaire pour convertir les pixels en mètres.",
        })
    if metadata.get("timing_state") == "needs_input":
        issues.append({
            "code": "timing_required",
            "message": "Le fichier ne suffit pas à vérifier le temps d’acquisition. Confirmez son origine pour calculer les vitesses.",
        })
    elif metadata.get("timing_state") == "unusable":
        issues.append({"code": "timing_unusable", "message": metadata["timing_error"]})
    return issues


def analyze_video(path: Path, calibration: dict | None = None, *, timing_mode: str = "auto",
                  capture_fps: float | None = None,
                  progress: Callable[[float], None] | None = None,
                  cancelled: Callable[[], bool] | None = None,
                  detection_mode: str = "hybrid") -> dict:
    if calibration is not None:
        _calibration(calibration)
    check_cancelled(cancelled)
    _update_progress(progress, 0.02)
    video = probe_video(path, timing_mode=timing_mode, capture_fps=capture_fps, cancelled=cancelled)
    result = analyze_observations(path, video, calibration, progress=progress, cancelled=cancelled,
                                  detection_mode=detection_mode)
    return estimate_launch(result) if calibration is None else result


def validate_calibration_video(calibration: dict, metadata: dict) -> None:
    _calibration(calibration)
    if (metadata["width"], metadata["height"]) != (calibration["width"], calibration["height"]):
        raise VisionError("La résolution affichée de la vidéo ne correspond pas à celle de la calibration.")
    if "rotation_deg" in calibration and metadata["rotation_deg"] != calibration["rotation_deg"]:
        raise VisionError("L’orientation vidéo a changé depuis cette calibration.")


def analyze_observations(path: Path, video: Video, calibration: dict | None, *,
                         progress: Callable[[float], None] | None = None,
                         cancelled: Callable[[], bool] | None = None,
                         detection_mode: str = "hybrid") -> dict:
    if detection_mode not in DETECTION_MODES:
        raise VisionError("Cette méthode de détection est inconnue.")
    check_cancelled(cancelled)
    metadata = video.metadata
    if calibration is not None:
        validate_calibration_video(calibration, metadata)
    _update_progress(progress, 0.16)
    if calibration is None or video.times_s is None:
        frames, quality, observed, code, reason = track_pixels(
            path, video, detection_mode, lambda fraction: _update_progress(progress, fraction), cancelled,
        )
        _update_progress(progress, 1.0)
        result = _result(frames, metadata, detection_mode, None, quality, code, reason,
                         observed=observed, version=PIXEL_VERSION)
    else:
        result = _analyze_calibrated(path, video, calibration, progress, cancelled, detection_mode)
    result["measurement_issues"] = measurement_issues(metadata, calibration)
    return result


def _analyze_calibrated(path: Path, video: Video, calibration: dict, progress: Callable | None,
                        cancelled: Callable | None, detection_mode: str) -> dict:
    assert video.times_s is not None
    metadata = video.metadata
    roi, diameter_px, meters_per_pixel = geometry(calibration)
    step = float(np.median(np.diff(video.times_s)))
    preroll_count = int(np.clip(round(0.10 / step), 3, 10))
    count = int(metadata["frame_count"])
    x, y, width, height = roi
    frames: list[dict] = []
    candidates: list[list[Candidate]] = []
    initial = []
    foreground = None
    stream = iter_frames(path, video, cancelled)
    try:
        for index, frame in enumerate(stream):
            cropped = frame[y:y + height, x:x + width]
            if index < preroll_count:
                initial.append(cropped.copy())
            if index == preroll_count:
                foreground = Foreground(initial, calibration, roi, diameter_px, detection_mode)
                initial.clear()
            tee_changed, points = foreground.process(cropped) if foreground is not None else (False, [])
            candidates.append(points)
            best = points[0] if points else None
            frames.append({
                "index": index,
                "pts_s": float(video.pts_s[index]),
                "t_s": float(video.times_s[index]),
                "point_px": list(best.px) if best is not None else None,
                "point_m": best.xy.tolist() if best is not None else None,
                "candidates_px": [list(candidate.px) for candidate in points],
                "search_roi_px": list(roi),
                "accepted": False,
                "residual_m": None,
                "tee_changed": tee_changed,
            })
            if index % 8 == 0:
                _update_progress(progress, 0.16 + 0.74 * (index + 1) / count)
    finally:
        stream.close()
    check_cancelled(cancelled)
    quality = {
        "usable_frames": 0, "projected": True, "fit_rmse_m": None,
        "indicator": "insufficient", "timing_interval_s": None,
    }
    launch = None
    code = None
    reason = None
    event = None
    if metadata["physical_fps"] < 27:
        code = "frame_rate"
        reason = "La fréquence physique est trop faible. Enregistrez à 30 i/s ou plus."
    elif foreground is None or count < preroll_count + 5:
        code = "short_capture"
        reason = "La capture est trop courte pour observer le départ et le vol initial."
    elif not foreground.visible_tee:
        code = "tee_contrast"
        reason = "La balle immobile est trop peu visible à la position calibrée."
    elif not departure_events(frames):
        code = "no_departure"
        reason = "Aucun départ de la balle depuis la position calibrée n’a été observé."
    else:
        event, selected, ambiguous = find_track(frames, candidates, step, calibration["ball_diameter_mm"] / 1000)
        if ambiguous:
            code = "ambiguous_track"
            reason = "Plusieurs trajectoires concurrentes ont été détectées. Vérifiez les images."
        else:
            launch, quality = fit_track(frames, selected, event, meters_per_pixel, calibration)
            if launch is None:
                code = "inadequate_track"
                reason = "Le départ est visible mais la trajectoire ne contient pas assez de points cohérents."
    quality.update({
        "ball_span_px": diameter_px, "pre_roll_frames": preroll_count,
        "tee_contrast_levels": foreground.base_contrast if foreground is not None else None,
        "physical_fps": metadata["physical_fps"], "frames_with_candidates": sum(bool(points) for points in candidates),
        "timing_attested": True,
    })
    _update_progress(progress, 1.0)
    observed = annotate_trace(frames, calibration["tee_px"], event, diameter_px)
    return _result(frames, metadata, detection_mode, launch, quality, code, reason, observed=observed)


def refit(result: dict, calibration: dict, corrections: dict[int, tuple[float, float] | None]) -> dict:
    """Re-estimate an annotated track. The caller persists the source and edit history."""
    _calibration(calibration)
    if not corrections:
        raise VisionError("Sélectionnez un point à déplacer ou à rejeter.")
    corrected = deepcopy(result)
    frames = corrected["frames"]
    _, _, meters_per_pixel = geometry(calibration)
    selected = {}
    for frame in frames:
        if frame["accepted"] and frame["point_px"] is not None and frame["point_m"] is not None:
            selected[frame["index"]] = Candidate(tuple(frame["point_px"]), np.asarray(frame["point_m"]), 0.0)
        frame["accepted"] = False
        frame["residual_m"] = None
    for index, point in corrections.items():
        if type(index) is not int or not 0 <= index < len(frames):
            raise VisionError("Une correction vise un index d’image invalide.")
        frame = frames[index]
        frame["manual"] = True
        if point is None:
            frame.update({"point_px": None, "point_m": None})
            selected.pop(index, None)
            continue
        if not (len(point) == 2 and np.isfinite(point).all()
                and 0 <= point[0] < calibration["width"] and 0 <= point[1] < calibration["height"]):
            raise VisionError("Un point corrigé est hors de l’image.")
        xy = pixels_to_plane([point], calibration)[0]
        frame.update({"point_px": list(point), "point_m": xy.tolist()})
        selected[index] = Candidate(tuple(point), xy, 0.0)
    if result["metadata"]["physical_fps"] < 27:
        raise VisionError("Aucune correction ne remplace un horodatage physique insuffisant.")
    ordered = sorted(selected.items())
    matched_events = departure_events(frames)
    event = next((index for index in reversed(matched_events) if ordered and index <= ordered[0][0]), None)
    launch, quality = fit_track(frames, ordered, event, meters_per_pixel, calibration)
    quality["manual_corrections"] = int(sum(bool(frame.get("manual")) for frame in frames))
    observed = annotate_trace(frames, calibration["tee_px"], event, result["quality"].get("ball_span_px"))
    return _result(
        frames, result["metadata"], f"{result['method'].split('+')[0]}+manual", launch,
        result["quality"] | quality, None if launch is not None else "manual_fit",
        None if launch is not None else "Les points corrigés ne suffisent pas à reconstruire une trajectoire cohérente.",
        observed=observed,
    )
