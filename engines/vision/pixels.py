"""Find a departure from a stationary ball using image geometry alone."""

from dataclasses import dataclass
from itertools import combinations
from math import hypot
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from .media import Video, check_cancelled, iter_frames

PIXEL_VERSION = "pixel-track/1.2"
SEARCH_SIZE = 960
PREROLL = 5
MIN_TRACK_POINTS = 3
MAX_ANCHORS = 14
MAX_SPOTS = 24
MORPH_KERNEL = np.ones((3, 3), dtype=np.uint8)


@dataclass(frozen=True)
class Spot:
    center: np.ndarray
    diameter: float
    score: float


@dataclass(frozen=True)
class Anchor:
    spot: Spot
    core: tuple[np.ndarray, np.ndarray]
    level: float
    contrast: float


def _spots(mask: np.ndarray, *, stationary: bool) -> list[Spot]:
    _, _, stats, centers = cv2.connectedComponentsWithStats(mask, connectivity=8)
    spots = []
    max_diameter = min(mask.shape) * 0.17
    for box, center in zip(stats[1:], centers[1:]):
        _, _, width, height, area = map(int, box)
        diameter = min(width, height)
        aspect = diameter / max(width, height)
        fill = area / (width * height)
        if not (4 <= diameter <= max_diameter and max(width, height) <= max_diameter * 3 and fill >= 0.43):
            continue
        if stationary and (aspect < 0.73 or not 0.53 <= fill <= 0.94):
            continue
        if not stationary and aspect < 0.16:
            continue
        spots.append(Spot(center, float(diameter), abs(fill - 0.76) + 0.43 * (1 - aspect)))
    return sorted(spots, key=lambda spot: spot.score)[:MAX_SPOTS]


def _anchors(background: np.ndarray) -> list[Anchor]:
    anchors = []
    height, width = background.shape
    for radius in (9, 17, 33, 65):
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (radius, radius))
        for operation in (cv2.MORPH_TOPHAT, cv2.MORPH_BLACKHAT):
            local = cv2.morphologyEx(background, operation, kernel)
            for spot in _spots(cv2.inRange(local, 19, 255), stationary=True):
                x, y = spot.center
                d = spot.diameter
                if min(x, y, width - x - 1, height - y - 1) < d:
                    continue
                if any(np.linalg.norm(anchor.spot.center - spot.center) < 0.6 * d for anchor in anchors):
                    continue
                yy, xx = np.mgrid[int(y - d):int(y + d) + 1, int(x - d):int(x + d) + 1]
                distance = np.hypot(xx - x, yy - y)
                core_mask = distance <= 0.34 * d
                core = (yy[core_mask], xx[core_mask])
                ring = (distance >= 0.68 * d) & (distance <= 0.95 * d)
                level = float(np.median(background[core]))
                contrast = abs(level - float(np.median(background[yy[ring], xx[ring]])))
                if contrast >= 18:
                    anchors.append(Anchor(spot, core, level, contrast))
    return sorted(anchors, key=lambda item: item.spot.score - 0.002 * min(item.contrast, 140))[:MAX_ANCHORS]


def _bright_references(background: np.ndarray) -> list[Anchor]:
    """Keep distinct bright cores, including a ball partially hidden by the head of the club."""
    _, _, stats, centers = cv2.connectedComponentsWithStats(cv2.inRange(background, 205, 255))
    result = []
    height, width = background.shape
    for box, center in zip(stats[1:], centers[1:]):
        _, _, w, h, area = map(int, box)
        d = max(w, h)
        x, y = center
        if (min(w, h) < 7 or min(w, h) < 0.58 * d or d > min(width, height) * 0.12
                or not 0.60 <= area / (w * h) <= 0.91 or min(x, y, width - x - 1, height - y - 1) < d):
            continue
        yy, xx = np.mgrid[int(y - d):int(y + d) + 1, int(x - d):int(x + d) + 1]
        distance = np.hypot(xx - x, yy - y)
        core = (yy[distance < 0.26 * d], xx[distance < 0.26 * d])
        ring = (distance >= 0.7 * d) & (distance < d)
        level = float(np.median(background[core]))
        contrast = level - float(np.median(background[yy[ring], xx[ring]]))
        if contrast >= 45 and level >= 220:
            result.append(Anchor(Spot(center, float(d), 0.0), core, level, contrast))
        if len(result) > MAX_ANCHORS:
            return []  # Too many plausible references. Never select one by scan order.
    return result


def _departure_only(references: list[Anchor], changes: list[list[bool]]) -> tuple[Anchor, int] | None:
    """A disappearance can bound the event, never provide a velocity or a flight path."""
    events = []
    for anchor, flags in zip(references, changes, strict=True):
        for i in range(6, len(flags) - 5):
            if (not any(flags[i - 6:i]) and all(flags[i:i + 6])
                    and sum(flags[:i]) <= 0.1 * i and sum(flags[i:]) >= 0.90 * (len(flags) - i)):
                events.append((anchor, i))
    return events[0] if len(events) == 1 else None


def _follow(axis: np.ndarray, candidates: list[list[Spot]], event: int, origin: Spot,
            seed: Spot, seed_index: int, velocity: np.ndarray) -> tuple[list[tuple[int, Spot]], float]:
    found = []
    costs = []
    d = origin.diameter
    for index in range(event, min(len(candidates), event + 160)):
        if found:
            last, spot = found[-1]
            gap = axis[index] - axis[last]
            if gap > 4.1:
                break
            prediction = spot.center + gap * velocity
        else:
            gap = 1.0
            prediction = seed.center + (axis[index] - axis[seed_index]) * velocity
        tolerance = max(1.05 * d, min(5 * d, 0.22 * np.linalg.norm(velocity))) * np.sqrt(gap)
        options = []
        for candidate in candidates[index]:
            ratio = candidate.diameter / d
            if not (0.33 <= ratio <= 2.45
                    and np.linalg.norm(candidate.center - origin.center) >= 0.55 * d):
                continue
            residual = float(np.linalg.norm(candidate.center - prediction))
            if residual <= tolerance:
                options.append((residual / tolerance + 0.35 * abs(np.log(ratio)) + candidate.score * 0.18, candidate))
        if not options:
            continue
        cost, selected = min(options, key=lambda item: item[0])
        found.append((index, selected))
        costs.append(cost)
        if len(found) >= 3:
            past, past_spot = found[-3]
            new_velocity = (selected.center - past_spot.center) / (axis[index] - axis[past])
            if np.dot(new_velocity, velocity) <= 0:
                return found[:-1], float(np.mean(costs[:-1]))
            velocity = 0.25 * velocity + 0.75 * new_velocity
    return found, float(np.mean(costs)) if costs else float("inf")


def _select_track(axis: np.ndarray, candidates: list[list[Spot]], anchors: list[Anchor],
                  changed: list[list[bool]]) -> tuple[Anchor | None, int | None, list[tuple[int, Spot]], str]:
    tracks = {}
    saw_departure = False
    for anchor, flags in zip(anchors, changed):
        d = anchor.spot.diameter
        origin = anchor.spot.center
        events = [i for i in range(PREROLL, len(flags) - 1)
                  if not any(flags[i - 2:i]) and all(flags[i:i + 2])]
        saw_departure |= bool(events)
        for event in events[:6]:
            seeds = []
            for index in range(event, min(event + 5, len(candidates))):
                found = [spot for spot in candidates[index]
                         if 0.4 <= spot.diameter / d <= 2.3 and np.linalg.norm(spot.center - origin) >= 0.55 * d]
                found.sort(key=lambda spot: spot.score + abs(np.log(spot.diameter / d)))
                if found:
                    seeds.append((index, found[:5]))
            for (first, left), (second, right) in combinations(seeds, 2):
                for a in left:
                    for b in right:
                        velocity = (b.center - a.center) / (axis[second] - axis[first])
                        speed = np.linalg.norm(velocity)
                        if speed < 0.28 * d:
                            continue
                        elapsed = float(np.dot(a.center - origin, velocity) / speed**2)
                        beginning = axis[first] - elapsed
                        origin_error = float(np.linalg.norm(a.center - elapsed * velocity - origin))
                        if elapsed < 0 or origin_error > 1.15 * d:
                            continue
                        if not axis[event - 1] - 1.15 <= beginning <= axis[event] + 1.5:
                            continue
                        trace, cost = _follow(axis, candidates, event, anchor.spot, a, first, velocity)
                        if (len(trace) < MIN_TRACK_POINTS
                                or np.linalg.norm(trace[-1][1].center - origin) < 1.8 * d):
                            continue
                        key = tuple((index, *spot.center) for index, spot in trace)
                        score = cost + 0.45 * origin_error / d + 0.15 * anchor.spot.score
                        if key not in tracks or score < tracks[key][0]:
                            tracks[key] = (score, anchor, event, trace)
    if not tracks:
        return None, None, [], "inadequate_track" if saw_departure else "no_departure"
    best_key, best = min(tracks.items(), key=lambda item: (-len(item[0]), item[1][0]))
    score, anchor, event, trace = best
    best_set = set(best_key)
    for key, other in tracks.items():
        if len(key) >= len(trace) - 1 and other[0] <= score + 0.18:
            if len(best_set.intersection(key)) < 0.45 * min(len(key), len(trace)):
                return None, None, [], "ambiguous_track"
    return anchor, event, trace, "ok"


def annotate_trace(frames: list[dict], start: list[float], event: int | None,
                   diameter: float | None = None) -> dict | None:
    previous = start
    total = 0.0
    final = None
    for frame in frames:
        frame["displacement_px"] = None
        frame["step_px"] = None
        point = frame["point_px"]
        if frame["accepted"] and point is not None:
            delta = [point[0] - start[0], point[1] - start[1]]
            step = hypot(point[0] - previous[0], point[1] - previous[1])
            frame.update(displacement_px=delta, step_px=step)
            total += step
            previous, final = point, delta
    if final is None:
        return None
    return {
        "start_px": start, "diameter_px": diameter, "departure_frame": event,
        "departure_interval_frames": [event - 1, event] if event else None,
        "distance_px": hypot(*final), "path_length_px": total,
    }


def _ball_profile(initial: list[np.ndarray], anchor: Anchor, factor: float) -> dict | None:
    """Measure the stationary silhouette independently of the detection kernel."""
    x, y = anchor.spot.center
    d = anchor.spot.diameter
    if d < 8 or anchor.contrast < 32 or anchor.spot.score > 0.21:
        return None
    yy, xx = np.mgrid[int(y - d):int(y + d) + 1, int(x - d):int(x + d) + 1]
    distance = np.hypot(xx - x, yy - y)
    diameters = []
    for frame in initial:
        crop = frame[yy, xx].astype(float)
        outside = np.median(crop[(distance > 0.73 * d) & (distance < 0.95 * d)])
        contrast = np.median(crop[distance < 0.29 * d]) - outside
        if abs(contrast) < 30:
            return None
        mask = (crop - outside) / contrast >= 0.5
        _, labels, stats, centers = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
        index = labels[round(y) - yy[0, 0], round(x) - xx[0, 0]]
        if not index:
            return None
        _, _, width, height, area = stats[index]
        center = centers[index] + [xx[0, 0], yy[0, 0]]
        diameter = float(np.sqrt(4 * area / np.pi))
        if (min(width, height) < 0.82 * max(width, height) or not 0.64 <= area / (width * height) <= 0.91
                or not 0.68 <= diameter / d <= 1.18 or np.linalg.norm(center - [x, y]) > 0.12 * d):
            return None
        diameters.append(diameter)
    median = float(np.median(diameters))
    if median < 8 or np.ptp(diameters) > median * 0.12:
        return None
    return {
        "diameters_px": [value / factor for value in diameters],
        "diameter_px": median / factor,
        "diameter_uncertainty_px": float(max(1, np.ptp(diameters))) / factor,
        "search_factor": factor,
    }


def track_pixels(path: Path, video: Video, detection_mode: str, progress: Callable[[float], None],
                 cancelled: Callable[[], bool] | None = None) -> tuple[list[dict], dict, dict | None, str | None, str | None]:
    metadata = video.metadata
    width, height, count = (metadata[key] for key in ("width", "height", "frame_count"))
    factor = min(1.0, SEARCH_SIZE / max(width, height))
    size = (round(width * factor), round(height * factor))
    multiplier = np.array([width / size[0], height / size[1]])

    def display_pixel(center: np.ndarray) -> list[float]:
        return ((center + 0.5) * multiplier - 0.5).tolist()

    frames, initial, motion = [], [], []
    anchors, changed = [], []
    references, disappeared = [], []
    background = previous = None
    unstable = 0
    stream = iter_frames(path, video, cancelled)
    try:
        for index, image in enumerate(stream):
            frame = cv2.resize(image, size, interpolation=cv2.INTER_AREA) if factor < 1 else image
            if index < PREROLL:
                initial.append(frame)
            if index == PREROLL:
                background = np.median(np.stack(initial), axis=0).astype(np.uint8)
                anchors = _anchors(background)
                changed = [[False] * PREROLL for _ in anchors]
                references = _bright_references(background)
                disappeared = [[False] * PREROLL for _ in references]
                previous = initial[-1]
            spots = []
            if background is not None:
                shift = int(np.median(frame[::12, ::12].astype(np.int16) - background[::12, ::12]))
                corrected = cv2.subtract(frame, shift) if shift >= 0 else cv2.add(frame, -shift)
                for anchor, flags in zip(anchors, changed):
                    level = float(np.median(corrected[anchor.core]))
                    flags.append(abs(level - anchor.level) >= max(12, 0.39 * anchor.contrast))
                for reference, flags in zip(references, disappeared):
                    level = float(np.median(corrected[reference.core]))
                    flags.append(reference.level - level >= max(40, 0.55 * reference.contrast))
                difference = cv2.absdiff(corrected, background)
                mask = cv2.inRange(difference, 17, 255)
                if cv2.countNonZero(mask) > mask.size * 0.20:
                    unstable += 1
                if detection_mode != "background":
                    temporal = cv2.inRange(cv2.absdiff(corrected, previous), 14, 255)
                    if detection_mode == "hybrid":
                        temporal = cv2.dilate(temporal, MORPH_KERNEL)
                    mask = cv2.bitwise_and(mask, temporal)
                previous = corrected
                if cv2.countNonZero(mask) <= mask.size * 0.20:
                    spots = _spots(cv2.morphologyEx(mask, cv2.MORPH_CLOSE, MORPH_KERNEL), stationary=False)
            motion.append(spots)
            pts = video.pts_s[index]
            points = [display_pixel(spot.center) for spot in spots]
            frames.append({
                "index": index, "pts_s": float(pts) if np.isfinite(pts) else None,
                "t_s": float(video.times_s[index]) if video.times_s is not None else None,
                "point_px": None, "point_m": None, "candidates_px": points,
                "search_roi_px": [0, 0, width, height], "accepted": False, "residual_m": None,
                "tee_changed": False,
            })
            if index % 8 == 0:
                progress(0.16 + 0.74 * (index + 1) / count)
    finally:
        stream.close()
    check_cancelled(cancelled)
    axis = np.arange(count, dtype=float)
    if metadata["presentation_fps"] is not None:
        axis = (video.pts_s - video.pts_s[0]) * metadata["presentation_fps"]
    anchor, event, trace, code = _select_track(axis, motion, anchors, changed)
    observed = None
    departure = None
    if anchor is not None:
        for index, spot in trace:
            frames[index].update(point_px=display_pixel(spot.center), accepted=True, span_px=spot.diameter / factor)
        observed = annotate_trace(frames, display_pixel(anchor.spot.center), event, anchor.spot.diameter / factor)
        observed["profile"] = _ball_profile(initial, anchor, factor)
    elif not anchors:
        code = "short_capture" if count <= PREROLL + MIN_TRACK_POINTS else "no_ball_reference"
    if not observed and unstable < max(3, 0.08 * count):
        candidate = _departure_only(references, disappeared)
        if candidate:
            stationary, index = candidate
            start = display_pixel(stationary.spot.center)
            departure = {"start_px": start, "interval_frames": [index - 1, index],
                         "diameter_px": stationary.spot.diameter / factor}
            frames[index - 1]["stationary_point_px"] = start
            frames[index]["tee_changed"] = True
            code = "inadequate_track"
    notes = []
    if np.median(initial[0]) < 40:
        notes.append("Image sombre. Augmentez l’éclairage autour de la balle.")
    if unstable >= max(3, 0.08 * count):
        notes.append("Des changements importants de scène perturbent le suivi. Stabilisez le téléphone.")
    if observed and len(trace) < 6:
        notes.append("Peu d’images de vol sont exploitables. Cadrez plus large ou augmentez la cadence de capture.")
    reasons = {
        "short_capture": "La vidéo est trop courte pour observer la balle immobile et son départ.",
        "no_ball_reference": "La balle immobile n’a pas été repérée. Montrez-la nettement pendant les premières images.",
        "no_departure": "Aucun départ de la balle n’a été observé. Vérifiez le cadrage autour du point de frappe.",
        "inadequate_track": "Le mouvement détecté manque de points cohérents. Vérifiez le flou, l’éclairage et le cadrage.",
        "ambiguous_track": "Plusieurs mouvements se ressemblent. Isolez la balle et stabilisez le téléphone.",
    }
    if departure:
        reasons["inadequate_track"] = ("Départ probable, mais trop peu d’images nettes de la balle en mouvement. "
                                       "Filmez de côté au ralenti et importez l’original sans montage.")
    return frames, {
        "usable_frames": len(trace), "projected": False, "fit_rmse_m": None,
        "indicator": "usable" if len(trace) >= 6 else "limited" if trace else "insufficient",
        "timing_interval_s": None, "ball_span_px": observed["diameter_px"] if observed else None,
        "frames_with_candidates": sum(bool(items) for items in motion), "capture_notes": notes,
        "dark": bool(np.median(initial[0]) < 40), "unstable": bool(unstable >= max(3, 0.08 * count)),
        "departure_candidate": departure,
    }, observed, None if observed else code, reasons.get(code)
