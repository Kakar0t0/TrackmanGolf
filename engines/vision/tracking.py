"""Foreground candidates and deterministic, speed-constrained planar tracking."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from math import atan2, degrees, hypot, sqrt

import cv2
import numpy as np

from . import VisionError
from .calibration import pixels_to_plane, plane_to_pixels

MIN_POINTS = 4
MAX_FIT_SPAN_S = 0.16
MAX_SPEED_M_S = 110.0
STANDARD_GRAVITY_M_S2 = 9.80665
MAX_CANDIDATES = 8
MORPH_KERNEL = np.ones((3, 3), dtype=np.uint8)


@dataclass(frozen=True)
class Candidate:
    px: tuple[float, float]
    xy: np.ndarray
    score: float


def geometry(calibration: dict) -> tuple[tuple[int, int, int, int], float, float]:
    diameter = float(calibration["ball_diameter_mm"]) / 1000
    projected = plane_to_pixels([
        (-diameter * 2, -0.15), (-diameter * 2, 1.7), (3.4, -0.15), (3.4, 1.7),
        (-diameter / 2, 0), (diameter / 2, 0),
    ], calibration)
    if not np.isfinite(projected).all():
        raise VisionError("La zone de recherche du plan calibré est invalide.")
    ball_px = float(np.linalg.norm(projected[-1] - projected[-2]))
    x0, y0 = map(int, np.floor(projected[:4].min(axis=0)))
    x1, y1 = map(int, np.ceil(projected[:4].max(axis=0)))
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(int(calibration["width"]), x1), min(int(calibration["height"]), y1)
    tee_x, tee_y = calibration["tee_px"]
    if ball_px < 4 or ball_px > min(x1 - x0, y1 - y0) / 5 or not (x0 <= tee_x < x1 and y0 <= tee_y < y1):
        raise VisionError("La balle ou la zone de départ est mal cadrée.")
    return (x0, y0, x1 - x0, y1 - y0), ball_px, diameter / ball_px


class Foreground:
    """Keep a fixed background, using local contrast instead of a fixed ball color."""

    def __init__(self, initial: list[np.ndarray], calibration: dict,
                 roi: tuple[int, int, int, int], diameter_px: float, method: str):
        self.background = np.median(np.stack(initial), axis=0).astype(np.uint8)
        self.background_sample = self.background[::12, ::12].astype(np.int16)
        self.previous = initial[-1]
        self.calibration = calibration
        self.x, self.y, self.width, self.height = roi
        self.diameter_px = diameter_px
        self.method = method
        self.tee_x = float(calibration["tee_px"][0]) - self.x
        self.tee_y = float(calibration["tee_px"][1]) - self.y
        if min(self.tee_x, self.width - self.tee_x, self.tee_y, self.height - self.tee_y) < diameter_px:
            raise VisionError("Laissez une marge autour de la balle immobile dans la zone de recherche.")
        radius = int(np.ceil(diameter_px * 1.12))
        left, top = int(self.tee_x) - radius, int(self.tee_y) - radius
        right, bottom = int(self.tee_x) + radius + 1, int(self.tee_y) + radius + 1
        self.tee_slice = (slice(max(0, top), bottom), slice(max(0, left), right))
        yy, xx = self.tee_slice
        dx = np.arange(xx.start, min(xx.stop, self.width)) - self.tee_x
        dy = np.arange(yy.start, min(yy.stop, self.height)) - self.tee_y
        distance = np.hypot(dx[None, :], dy[:, None])
        self.tee_core = distance <= 0.39 * diameter_px
        ring = (distance >= 0.69 * diameter_px) & (distance <= 1.05 * diameter_px)
        patch = self.background[self.tee_slice]
        self.base_contrast = float(abs(np.median(patch[self.tee_core]) - np.median(patch[ring])))
        self.reference_level = float(np.median(patch[self.tee_core]))
        self.contrast_threshold = int(max(10, min(55, 0.31 * self.base_contrast)))

    @property
    def visible_tee(self) -> bool:
        return self.base_contrast >= 12

    def process(self, frame: np.ndarray) -> tuple[bool, list[Candidate]]:
        # Correct a global exposure shift, using decimated pixels away from local motion.
        frame_sample = frame[::12, ::12].astype(np.int16)
        shift = int(np.median(frame_sample - self.background_sample))
        corrected = cv2.subtract(frame, shift) if shift >= 0 else cv2.add(frame, -shift)
        background_difference = cv2.absdiff(corrected, self.background)
        temporal_difference = cv2.absdiff(corrected, self.previous)
        self.previous = corrected
        tee_level = float(np.median(corrected[self.tee_slice][self.tee_core]))
        changed = abs(tee_level - self.reference_level) >= max(10, 0.37 * self.base_contrast)
        _, mask_bg = cv2.threshold(background_difference, self.contrast_threshold, 255, cv2.THRESH_BINARY)
        _, mask_time = cv2.threshold(temporal_difference, self.contrast_threshold, 255, cv2.THRESH_BINARY)
        if self.method == "background":
            mask = mask_bg
        elif self.method == "interframe":
            # A temporal component is ambiguous between arrival and departure.
            # Suppress pixels that agree with the pre-shot background.
            mask = cv2.bitwise_and(mask_time, mask_bg)
        else:
            motion_region = cv2.dilate(mask_time, MORPH_KERNEL)
            mask = cv2.bitwise_and(mask_bg, motion_region)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, MORPH_KERNEL)
        _, _, boxes, centers = cv2.connectedComponentsWithStats(mask, connectivity=8)
        candidates = []
        d = self.diameter_px
        for box, center in zip(boxes[1:], centers[1:]):
            _, _, width, height, area = box
            if not (0.12 * d * d <= area <= 8.5 * d * d and 0.28 * d <= min(width, height) <= 2.8 * d
                    and max(width, height) <= 9.0 * d):
                continue
            pixel = (float(center[0] + self.x), float(center[1] + self.y))
            shape = abs(min(width, height) / d - 1.0) + max(0, max(width, height) / d - 2.0) * 0.1
            candidates.append((shape, pixel))
        candidates.sort(key=lambda item: item[0])
        results = []
        for score, pixel in candidates[:4 * MAX_CANDIDATES]:
            try:
                xy = pixels_to_plane([pixel], self.calibration)[0]
            except VisionError:
                continue
            if xy[0] >= 0.008 and xy[1] >= -0.12:
                results.append(Candidate(pixel, xy, float(score)))
            if len(results) >= MAX_CANDIDATES:
                break
        return changed, results


def departure_events(frames: list[dict]) -> list[int]:
    return [
        index for index in range(2, len(frames) - 1)
        if not frames[index - 2]["tee_changed"] and not frames[index - 1]["tee_changed"]
        and frames[index]["tee_changed"] and frames[index + 1]["tee_changed"]
    ]


def _match(frames: list[dict], candidates: list[list[Candidate]], window: range,
           start: float, velocity: np.ndarray, step: float) -> tuple[list[tuple[int, Candidate]], float]:
    samples = []
    errors = []
    speed = np.linalg.norm(velocity)
    for index in window:
        elapsed = float(frames[index]["t_s"] - start)
        if elapsed < 0:
            continue
        if samples and frames[index]["t_s"] - frames[samples[-1][0]]["t_s"] > max(0.04, 3.15 * step):
            break
        if not candidates[index]:
            continue
        prediction = velocity * elapsed
        expected = min(0.09, 0.018 + 4.9 * elapsed**2 + 0.04 * speed * elapsed)
        selected = min(candidates[index], key=lambda candidate: np.linalg.norm(prediction - candidate.xy))
        residual = float(np.linalg.norm(prediction - selected.xy))
        if residual <= expected:
            samples.append((index, selected))
            errors.append(residual + 0.002 * selected.score)
    return samples, float(np.mean(errors)) if errors else float("inf")


def find_track(frames: list[dict], candidates: list[list[Candidate]], step: float,
               diameter_m: float) -> tuple[int | None, list[tuple[int, Candidate]], bool]:
    best: list[tuple[int, Candidate]] = []
    best_event = None
    best_score = (0, float("-inf"))
    alternate_tracks: dict[tuple, tuple[float, list[tuple[int, Candidate]]]] = {}
    for event in departure_events(frames)[:15]:
        begin = frames[event]["t_s"]
        stop = int(np.searchsorted([frame["t_s"] for frame in frames], begin + MAX_FIT_SPAN_S, side="right"))
        window = range(event, stop)
        seed_frames = [index for index in window if candidates[index] and frames[index]["t_s"] - begin <= max(0.045, 3.1 * step)]
        for first, second in combinations(seed_frames[:6], 2):
            delta_t = frames[second]["t_s"] - frames[first]["t_s"]
            for left in candidates[first]:
                for right in candidates[second]:
                    velocity = (right.xy - left.xy) / delta_t
                    speed = float(np.linalg.norm(velocity))
                    if not (0.2 < velocity[0] and 0.3 <= speed <= MAX_SPEED_M_S
                            and -35 <= degrees(atan2(velocity[1], velocity[0])) <= 83):
                        continue
                    elapsed = float(np.dot(left.xy, velocity) / speed**2)
                    start = frames[first]["t_s"] - elapsed
                    if elapsed < 0 or not begin - 1.65 * step <= start <= begin + max(0.03, step):
                        continue
                    origin_error = float(np.linalg.norm(left.xy - elapsed * velocity))
                    if origin_error > max(0.045, 1.15 * diameter_m):
                        continue
                    samples, error = _match(frames, candidates, window, start, velocity, step)
                    if len(samples) < MIN_POINTS:
                        continue
                    if float(np.linalg.norm(samples[-1][1].xy - samples[0][1].xy)) < max(0.052, diameter_m * 1.3):
                        continue
                    penalty = error + 0.7 * origin_error
                    key = tuple((index, item.px) for index, item in samples)
                    stored = alternate_tracks.get(key)
                    if stored is None or penalty < stored[0]:
                        alternate_tracks[key] = (penalty, samples)
                    score = (len(samples), -penalty)
                    if score > best_score:
                        best_score, best, best_event = score, samples, event
    if not best:
        return None, [], False
    best_keys = {(index, item.px) for index, item in best}
    for key, (penalty, other) in alternate_tracks.items():
        # Similar support for a substantially different trace is an ambiguous detection.
        if len(other) >= len(best) - 1 and penalty < -best_score[1] + 0.013:
            overlap = len(best_keys.intersection(key))
            if overlap < 0.45 * min(len(other), len(best)):
                return best_event, best, True
    return best_event, best, False


def fit_track(frames: list[dict], selected: list[tuple[int, Candidate]], event: int | None,
              meters_per_pixel: float, calibration: dict) -> tuple[dict | None, dict]:
    quality = {
        "usable_frames": 0, "projected": True, "fit_rmse_m": None,
        "indicator": "insufficient", "timing_interval_s": None,
    }
    if len(selected) < MIN_POINTS:
        return None, quality
    first_time = frames[selected[0][0]]["t_s"]
    selected = [(index, point) for index, point in selected
                if frames[index]["t_s"] - first_time <= MAX_FIT_SPAN_S + 1e-8]
    if len(selected) < MIN_POINTS:
        return None, quality
    times = np.asarray([frames[index]["t_s"] for index, _ in selected])
    coords = np.asarray([point.xy for _, point in selected])
    step = float(np.median(np.diff([frame["t_s"] for frame in frames])))
    if times[-1] - times[0] < max(step * 2.7, 0.009):
        return None, quality
    keep = np.ones(len(selected), dtype=bool)
    pixel_floor_m = meters_per_pixel * max(
        calibration.get("quality", {}).get("annotation_floor_px", 0.6),
        float(calibration["reprojection_rmse_px"] or 0), float(calibration["pose_rmse_px"] or 0),
    )
    for _ in range(2):
        center = float(np.mean(times[keep]))
        design = np.column_stack((np.ones(len(times)), times - center))
        params = np.linalg.lstsq(design[keep], coords[keep], rcond=None)[0]
        residuals = np.linalg.norm(coords - design @ params, axis=1)
        median = float(np.median(residuals[keep]))
        threshold = max(3.4 * pixel_floor_m, min(0.032, 2.6 * median))
        proposed = keep & (residuals <= threshold)
        if np.count_nonzero(proposed) < MIN_POINTS or np.array_equal(keep, proposed):
            break
        keep = proposed
    # Refit after removal and evaluate all logged residuals with the final parameters.
    center = float(np.mean(times[keep]))
    design = np.column_stack((np.ones(len(times)), times - center))
    intercept, linear_velocity = np.linalg.lstsq(design[keep], coords[keep], rcond=None)[0]
    vx = float(linear_velocity[0])
    if vx <= 0.0:
        return None, quality
    estimated_start = center - float(intercept[0]) / vx
    shape = "local_linear"
    gravity = 0.0
    velocity = linear_velocity
    linear_errors = coords - design @ np.stack((intercept, linear_velocity))
    errors = linear_errors
    # Otherwise a measured upward arc over the fitting window biases the local
    # straight-line tangent downwards. Prefer the gravity correction only when
    # the observed arc is compatible with it.
    above_tee_m = float(np.max(coords[keep, 1]))
    if linear_velocity[1] > 0.75 and above_tee_m > 1.5 * float(calibration["ball_diameter_mm"]) / 1000:
        correction = np.zeros_like(coords)
        correction[:, 1] = 0.5 * STANDARD_GRAVITY_M_S2 * (times - estimated_start)**2
        adjusted = coords + correction
        candidate = np.linalg.lstsq(design[keep], adjusted[keep], rcond=None)[0]
        corrected_errors = adjusted - design @ candidate
        if np.linalg.norm(corrected_errors[keep]) <= 1.10 * np.linalg.norm(linear_errors[keep]):
            intercept, velocity = candidate
            errors = corrected_errors
            shape = "gravity_adjusted"
            gravity = STANDARD_GRAVITY_M_S2
    residuals = np.linalg.norm(errors, axis=1)
    used = int(np.count_nonzero(keep))
    rmse = float(np.sqrt(np.mean(residuals[keep] ** 2)))
    if event is None:
        event_lower = max(0.0, estimated_start - 0.5 * step)
    else:
        event_lower = frames[event - 1]["t_s"]
    earliest_moving = float(times[np.where(keep)[0][0]])
    if estimated_start < event_lower - 1.5 * step or estimated_start > earliest_moving + step:
        quality.update({"fit_rmse_m": rmse})
        return None, quality
    departure = max(event_lower, min(earliest_moving, estimated_start))
    initial = intercept + (departure - center) * velocity
    initial[1] -= 0.5 * gravity * (departure - estimated_start)**2
    vy = float(velocity[1]) - gravity * (departure - estimated_start)
    speed = hypot(vx, vy)
    angle = degrees(atan2(vy, vx))
    geometry_error = max(0.018, float(calibration["ball_diameter_mm"]) / 1000 * 0.62)
    if not 0.3 <= speed <= MAX_SPEED_M_S or not -35 <= angle <= 83 or rmse > geometry_error:
        quality.update({"fit_rmse_m": rmse})
        return None, quality
    if np.linalg.norm(initial) > max(0.05, speed * 0.35 * step):
        quality.update({"fit_rmse_m": rmse})
        return None, quality
    temporal_leverage = float(np.sum((times[keep] - center) ** 2))
    if np.ptp(times[keep]) < max(2.7 * step, 0.009) or temporal_leverage <= 0:
        return None, quality
    velocity_sd = np.sqrt((np.sum(errors[keep] ** 2, axis=0) / (used - 2) + pixel_floor_m**2) / temporal_leverage)
    linear_speed = hypot(*linear_velocity)
    linear_angle = degrees(atan2(linear_velocity[1], linear_velocity[0]))
    speed_sd = hypot(hypot(vx * velocity_sd[0], vy * velocity_sd[1]) / speed, speed - linear_speed)
    angle_sd = hypot(degrees(hypot(vy * velocity_sd[0], vx * velocity_sd[1]) / speed**2), angle - linear_angle)
    interval = [float(event_lower), earliest_moving]
    for (index, candidate), accepted, residual in zip(selected, keep, residuals):
        frames[index].update({
            "point_px": list(candidate.px), "point_m": candidate.xy.tolist(),
            "accepted": bool(accepted), "residual_m": float(residual),
        })
    for frame in frames:
        if frame["point_m"] is None or frame["residual_m"] is not None or not times[0] <= frame["t_s"] <= times[-1]:
            continue
        prediction = intercept + (frame["t_s"] - center) * velocity
        prediction[1] -= 0.5 * gravity * (frame["t_s"] - estimated_start)**2
        frame["residual_m"] = float(np.linalg.norm(np.asarray(frame["point_m"]) - prediction))
    quality.update({
        "usable_frames": used, "fit_rmse_m": rmse,
        "indicator": "usable" if used >= 6 and speed_sd / speed <= 0.05 and calibration.get("model") != "homography" else "limited",
        "timing_interval_s": interval, "fit_model": shape,
    })
    return {
        "speed_m_s": speed, "angle_deg": angle, "departure_s": float(departure),
        "departure_interval_s": interval, "x_m": float(initial[0]), "y_m": float(initial[1]),
        "vx_m_s": vx, "vy_m_s": vy, "speed_uncertainty_m_s": float(speed_sd),
        "angle_uncertainty_deg": float(angle_sd),
    }, quality
