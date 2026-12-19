"""Compare optical detection methods against reproducible synthetic references."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from engines.vision import VisionError
from engines.vision.analysis import DETECTION_MODES, VERSION, analyze_video
from engines.vision.calibration import calibrate

from .generator import generate_dataset

CASES = (
    ("putting_30", "putting", {"fps": 30, "speed_m_s": 1.8, "angle_deg": 0.0}),
    ("short_approach_60", "approche", {"fps": 60, "speed_m_s": 15, "angle_deg": 25, "perspective_deg": -20}),
    ("wedge_120", "wedge", {"fps": 120, "speed_m_s": 28, "angle_deg": 36, "occlusions": (2,)}),
    ("dark_short_iron_120", "fer court", {"fps": 120, "speed_m_s": 38, "angle_deg": 19,
                                       "dark_ball": True, "distractor": True}),
    ("long_iron_slow_export", "fer long", {"fps": 120, "export_fps": 30, "speed_m_s": 43, "angle_deg": 16}),
    ("fairway_variable_pts", "bois", {"fps": 240, "speed_m_s": 52, "angle_deg": 13,
                                    "dropped_frames": (1, 4), "perspective_deg": 23}),
    ("driver_240", "driver", {"fps": 240, "speed_m_s": 69, "angle_deg": 12, "distractor": True}),
    ("driver_out_of_frame_30", "driver", {"fps": 30, "speed_m_s": 73, "angle_deg": 11}),
    ("driver_blur_dim_120", "driver", {"fps": 120, "speed_m_s": 63, "angle_deg": 12,
                                     "lighting": 0.32, "noise_sigma": 16, "exposure_s": 1 / 258}),
    ("driver_scale_bias", "driver", {"fps": 240, "speed_m_s": 57, "angle_deg": 14,
                                    "calibration_scale_error": 0.05}),
    ("below_minimum_fps", "fer court", {"fps": 20, "speed_m_s": 30, "angle_deg": 19}),
    ("negative_stationary", "témoin", {"fps": 60, "stationary": True, "distractor": True}),
    ("negative_empty", "témoin", {"fps": 60, "ball_visible": False, "distractor": True}),
)


def _errors(values: list[float]) -> dict | None:
    if not values:
        return None
    errors = np.asarray(values, dtype=float)
    absolute = np.abs(errors)
    return {
        "n": len(errors), "mae": float(np.mean(absolute)), "rmse": float(np.sqrt(np.mean(errors**2))),
        "bias": float(np.mean(errors)), "median_absolute": float(np.median(absolute)),
        "p95_absolute": float(np.percentile(absolute, 95)),
    }


def _aggregate(rows: list[dict]) -> dict:
    positive = sum(row["expected_shot"] for row in rows)
    negative = len(rows) - positive
    detected = [row for row in rows if row["expected_shot"] and row["detected"]]
    false_positives = sum(row["detected"] and not row["expected_shot"] for row in rows)
    durations = [row["analysis_s"] for row in rows if row["analysis_s"] is not None]
    return {
        "n": len(rows), "positive": positive, "negative": negative,
        "detected": len(detected), "missed": positive - len(detected), "false_positives": false_positives,
        "true_negatives": negative - false_positives,
        "detection_rate": len(detected) / positive if positive else None,
        "failure_rate": (positive - len(detected)) / positive if positive else None,
        "false_positive_rate": false_positives / negative if negative else None,
        "speed_error_m_s": _errors([row["speed_error_m_s"] for row in detected]),
        "speed_relative_error": _errors([row["speed_relative_error"] for row in detected]),
        "angle_error_deg": _errors([row["angle_error_deg"] for row in detected]),
        "departure_error_s": _errors([row["departure_error_s"] for row in detected]),
        "analysis_median_s": float(np.median(durations)) if durations else None,
        "analysis_p95_s": float(np.percentile(durations, 95)) if durations else None,
    }


def _groups(rows: list[dict], key: str) -> dict:
    return {name: _aggregate([row for row in rows if row[key] == name])
            for name in sorted({row[key] for row in rows})}


def benchmark(output_dir: Path, methods: tuple[str, ...] = ("background", "interframe", "hybrid")) -> dict:
    rows = []
    for index, (case, category, parameters) in enumerate(CASES):
        fixture = generate_dataset(output_dir / case, seed=1701 + index, **parameters)
        truth = fixture["truth"]
        calibration_start = perf_counter()
        try:
            calibration = calibrate(fixture["intrinsic_images"], fixture["pose_image"], **fixture["calibration_args"])
            calibration_error = None
        except VisionError as error:
            calibration = None
            calibration_error = str(error)
        calibration_s = perf_counter() - calibration_start
        for method in methods:
            row = {
                "case": case, "category": category, "configuration": f"{truth['fps']} fps {fixture['timing_mode']}",
                "method": method, "seed": truth["seed"], "expected_shot": truth["has_shot"], "detected": False,
                "truth_speed_m_s": truth["speed_m_s"], "truth_angle_deg": truth["angle_deg"],
                "calibration_s": calibration_s, "analysis_s": None,
                "camera_reprojection_rmse_px": None, "pose_reprojection_rmse_px": None,
                "parameters": parameters, "manifest": fixture["manifest"],
            }
            if calibration is None:
                row["reason"] = calibration_error
                rows.append(row)
                continue
            row.update({
                "camera_reprojection_rmse_px": calibration["reprojection_rmse_px"],
                "pose_reprojection_rmse_px": calibration["pose_rmse_px"],
            })
            start = perf_counter()
            try:
                result = analyze_video(Path(fixture["file"]), calibration,
                                       timing_mode=fixture["timing_mode"], capture_fps=fixture["capture_fps"],
                                       detection_mode=method)
            except VisionError as error:
                row.update({"reason": str(error), "analysis_s": perf_counter() - start})
                rows.append(row)
                continue
            launch = result["launch"]
            row.update({
                "analysis_s": perf_counter() - start, "detected": launch is not None,
                "reason": result["reason_code"], "usable_frames": result["quality"]["usable_frames"],
                "physical_fps": result["metadata"]["physical_fps"],
                "variable_frame_rate": result["metadata"]["variable_frame_rate"],
            })
            if launch is not None:
                row["speed_m_s"] = launch["speed_m_s"]
                row["angle_deg"] = launch["angle_deg"]
                if truth["has_shot"]:
                    row.update({
                        "speed_error_m_s": launch["speed_m_s"] - truth["speed_m_s"],
                        "speed_relative_error": (launch["speed_m_s"] - truth["speed_m_s"]) / truth["speed_m_s"],
                        "angle_error_deg": launch["angle_deg"] - truth["angle_deg"],
                        "departure_error_s": launch["departure_s"] - truth["departure_s"],
                    })
            rows.append(row)
        print(f"{case} traité", flush=True)
    by_method = {}
    for method in methods:
        method_rows = [row for row in rows if row["method"] == method]
        by_method[method] = {
            "overall": _aggregate(method_rows),
            "by_category": _groups(method_rows, "category"),
            "by_configuration": _groups(method_rows, "configuration"),
        }
    return {"source": "synthetic", "engine_version": VERSION, "methods": by_method, "cases": rows}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--methods", nargs="+", choices=sorted(DETECTION_MODES),
                        default=("background", "interframe", "hybrid"))
    args = parser.parse_args()
    report = benchmark(args.output_dir, tuple(dict.fromkeys(args.methods)))
    destination = args.report or (args.output_dir / "report.json")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2, allow_nan=False, ensure_ascii=False), encoding="utf-8")
    print(destination, flush=True)


if __name__ == "__main__":
    main()
