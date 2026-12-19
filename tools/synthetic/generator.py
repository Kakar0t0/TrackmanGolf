"""Reproduce synthetic calibration pictures, video, and optical ground truth."""

from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np

from engines.vision import VisionError
from engines.vision.media import binary

VERSION = "synthetic-optical/1.0"
BOARD_COLS, BOARD_ROWS = 8, 5
SQUARE_M = 0.055
BALL_DIAMETER_M = 0.04267


def _project(xyz: np.ndarray, rotation: np.ndarray, translation: np.ndarray,
             matrix: np.ndarray, distortion: np.ndarray | None) -> np.ndarray:
    rvec, _ = cv2.Rodrigues(rotation)
    points, _ = cv2.projectPoints(np.asarray(xyz, dtype=float), rvec, translation, matrix, distortion)
    return points.reshape(-1, 2)


def _rotation(angles: tuple[float, float, float]) -> np.ndarray:
    delta, _ = cv2.Rodrigues(np.radians(angles))
    return delta @ np.diag([1.0, -1.0, -1.0])


def _board_texture() -> np.ndarray:
    yy, xx = np.indices((BOARD_ROWS + 1, BOARD_COLS + 1))
    squares = np.where((xx + yy) % 2, 237, 18).astype(np.uint8)
    return np.repeat(np.repeat(squares, 48, axis=0), 48, axis=1)


def _board_image(texture: np.ndarray, matrix: np.ndarray, remap: np.ndarray,
                 rotation: np.ndarray, translation: np.ndarray) -> np.ndarray:
    height, width = remap.shape[:2]
    th, tw = texture.shape
    object_corners = np.array([
        [-SQUARE_M, BOARD_ROWS * SQUARE_M, 0],
        [BOARD_COLS * SQUARE_M, BOARD_ROWS * SQUARE_M, 0],
        [BOARD_COLS * SQUARE_M, -SQUARE_M, 0],
        [-SQUARE_M, -SQUARE_M, 0],
    ])
    projected = _project(object_corners, rotation, translation, matrix, None)
    source = np.float32([[-0.5, -0.5], [tw - 0.5, -0.5], [tw - 0.5, th - 0.5], [-0.5, th - 0.5]])
    transform = cv2.getPerspectiveTransform(source, (2 * projected + 0.5).astype(np.float32))
    ideal_big = cv2.warpPerspective(texture, transform, (2 * width, 2 * height), borderValue=151)
    ideal = cv2.resize(ideal_big, (width, height), interpolation=cv2.INTER_AREA)
    return cv2.remap(ideal, remap, None, cv2.INTER_LINEAR, borderValue=151)


def _save_image(path: Path, image: np.ndarray) -> None:
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise VisionError("Une image du jeu synthétique n’a pas pu être encodée.")
    path.write_bytes(encoded.tobytes())


def _draw_ball(image: np.ndarray, ball_pixels: list[tuple[np.ndarray, float] | None], level: float) -> None:
    height, width = image.shape
    sample_count = len(ball_pixels)
    ball_pixels = [item for item in ball_pixels if item is not None
                   and 0 < item[1] < max(width, height)
                   and -item[1] <= item[0][0] <= width + item[1]
                   and -item[1] <= item[0][1] <= height + item[1]]
    if not ball_pixels:
        return
    xmin = max(0, math.floor(min(uv[0] - radius - 2 for uv, radius in ball_pixels)))
    xmax = min(width, math.ceil(max(uv[0] + radius + 3 for uv, radius in ball_pixels)))
    ymin = max(0, math.floor(min(uv[1] - radius - 2 for uv, radius in ball_pixels)))
    ymax = min(height, math.ceil(max(uv[1] + radius + 3 for uv, radius in ball_pixels)))
    if xmin >= xmax or ymin >= ymax:
        return
    total = np.zeros((ymax - ymin, xmax - xmin), dtype=np.float32)
    for (x, y), radius in ball_pixels:
        disk = np.zeros(total.shape, dtype=np.uint8)
        center = (int(round((x - xmin) * 32)), int(round((y - ymin) * 32)))
        cv2.circle(disk, center, max(1, int(round(radius * 32))), 255, -1, cv2.LINE_AA, shift=5)
        total += disk
    opacity = total / (sample_count * 255)
    crop = image[ymin:ymax, xmin:xmax]
    crop[:] = (crop * (1 - opacity) + level * opacity).astype(np.uint8)


def generate_dataset(output_dir: Path, *, seed: int = 1701, speed_m_s: float = 43.0,
                     angle_deg: float = 15.0, fps: int = 240, perspective_deg: float = 10.0,
                     noise_sigma: float = 2.0, exposure_s: float | None = None,
                     lighting: float = 1.0, dark_ball: bool = False,
                     occlusions: tuple[int, ...] = (), dropped_frames: tuple[int, ...] = (),
                     calibration_scale_error: float = 0.0, stationary: bool = False,
                     ball_visible: bool = True, export_fps: int | None = None,
                     codec: str = "h264", extension: str = ".mp4",
                     distractor: bool = False, reference_markers: bool = False,
                     capture_tag: bool = False) -> dict:
    """Render a purposive fixture, including the camera and exact per-frame positions.

    Occlusion and drop indices are relative to the first nominal frame after departure.
    An export FPS changes presentation timestamps while retaining every acquisition image.
    """
    output_dir = Path(output_dir).resolve()
    if not (10 <= fps <= 480 and (export_fps is None or 10 <= export_fps <= 480)
            and 0.0 <= angle_deg <= 75 and 0 <= speed_m_s <= 105
            and abs(perspective_deg) <= 35 and 0 <= noise_sigma <= 40 and 0.15 <= lighting <= 1.4
            and -0.25 <= calibration_scale_error <= 0.25 and codec in {"h264", "hevc"}
            and extension in {".mp4", ".mov"}):
        raise VisionError("Les paramètres du jeu optique synthétique sont hors limites.")
    exposure = exposure_s if exposure_s is not None else min(1 / 3600, 0.6 / fps)
    if not 0 <= exposure <= 1 / fps or (export_fps is not None and dropped_frames):
        raise VisionError("L’exposition et la chronologie de la séquence synthétique sont incompatibles.")
    output_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    width, height = 960, 540
    matrix = np.array([[758.0, 0, 479.0], [0, 757.0, 267.0], [0, 0, 1.0]])
    distortion = np.array([-0.125, 0.043, 0.0011, -0.0007, 0.0])
    xx, yy = np.meshgrid(np.arange(width), np.arange(height))
    observed = np.column_stack((xx.ravel(), yy.ravel())).astype(np.float32)
    remap = cv2.undistortPoints(observed, matrix, distortion, P=matrix).reshape(height, width, 2)
    texture = _board_texture()
    views = [
        ((-19.0, -22.0, 7.0), (-0.23, -0.12, 0.98)),
        ((23.0, 15.0, -11.0), (0.25, -0.12, 1.20)),
        ((-27.0, 19.0, 6.0), (0.15, 0.16, 1.18)),
        ((18.0, -24.0, 13.0), (-0.25, 0.16, 1.17)),
        ((12.0, -8.0, -17.0), (0.0, -0.085, 0.93)),
        ((-8.0, 14.0, 20.0), (-0.03, 0.10, 0.88)),
        ((-11.0, -29.0, -8.0), (0.21, 0.048, 0.99)),
        ((27.0, 25.0, 10.0), (-0.14, 0.04, 1.11)),
    ]
    intrinsic_paths = []
    board_center = np.array([(BOARD_COLS - 1) * SQUARE_M / 2, (BOARD_ROWS - 1) * SQUARE_M / 2, 0])
    for index, (angles, center) in enumerate(views, 1):
        rotation = _rotation(angles)
        translation = np.asarray(center) - rotation @ board_center
        image = _board_image(texture, matrix, remap, rotation, translation)
        path = output_dir / f"intrinsic-{index:02}.png"
        _save_image(path, image)
        intrinsic_paths.append(str(path))
    rotation = _rotation((3.0, perspective_deg, -2.0))
    translation = np.array([-0.19, 0.18, 2.58])
    tee = np.array([-0.56, -0.13, 0.0])
    tee_uv = _project(tee.reshape(1, 3), rotation, translation, matrix, distortion)[0]
    reference = None
    if reference_markers:
        coordinates = tee + np.array([[-0.38, 0.72, 0], [1.32, 0.72, 0], [1.32, -0.28, 0], [-0.38, -0.28, 0]])
        reference = {
            "reference_px": _project(coordinates, rotation, translation, matrix, distortion).tolist(),
            "width_mm": 1700.0, "height_mm": 1000.0, "tee_px": tee_uv.tolist(),
        }

    def optical_ball(positions: np.ndarray) -> list[tuple[np.ndarray, float] | None]:
        edges = positions + np.array([BALL_DIAMETER_M / 2, 0.0, 0.0])
        values = _project(np.concatenate((positions, edges)), rotation, translation, matrix, distortion)
        projected, projected_edge = np.split(values, 2)
        depths = positions @ rotation[2] + translation[2]
        radii = np.linalg.norm(projected_edge - projected, axis=1)
        return [(point, float(radius)) if depth > 0.15 else None
                for point, radius, depth in zip(projected, radii, depths)]

    pose_image = _board_image(texture, matrix, remap, rotation, translation)
    _draw_ball(pose_image, optical_ball(tee.reshape(1, 3)), 232)
    pose_path = output_dir / "pose.png"
    _save_image(pose_path, pose_image)
    path = output_dir / f"capture{extension}"
    departure = 0.315
    frame_count = int(np.ceil(0.73 * fps))
    first_moving = math.floor(departure * fps) + 1
    drop_indices = {first_moving + index for index in dropped_frames}
    if any(not 1 <= index < frame_count for index in drop_indices):
        raise VisionError("Un index d’image manquante est hors de la séquence.")
    angle = math.radians(angle_deg)
    vx = speed_m_s * math.cos(angle)
    vy = speed_m_s * math.sin(angle)
    row_fade = yy / height
    base = 62 + 19 * row_fade + 7 * np.cos(xx / 114) + 5 * np.sin((xx + yy) / 26)
    if dark_ball:
        base += 88
    fixed_pattern = rng.normal(0.0, 2.8, (height, width))
    exposure_samples = np.linspace(-exposure / 2, exposure / 2, 9) if exposure else np.array([0.0])
    frame_truth = []

    def position(times: np.ndarray) -> np.ndarray:
        elapsed = np.zeros(len(times)) if stationary else np.maximum(0.0, times - departure)
        horizontal = vx * elapsed
        vertical = np.maximum(0.0, vy * elapsed - 0.5 * 9.80665 * elapsed**2)
        return tee + np.column_stack((horizontal, vertical, np.zeros(len(times))))

    command = [
        binary("ffmpeg"), "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pixel_format", "gray",
        "-video_size", f"{width}x{height}", "-framerate", str(export_fps or fps), "-i", "pipe:0",
    ]
    if drop_indices:
        mask = "+".join(f"eq(n\\,{index})" for index in sorted(drop_indices))
        command.extend(["-vf", f"select=not({mask})", "-fps_mode", "passthrough"])
    command.extend(["-an", "-c:v", "libx264" if codec == "h264" else "libx265",
                    "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "15", "-threads", "2"])
    if codec == "hevc":
        command.extend(["-x265-params", "pools=1:frame-threads=1", "-tag:v", "hvc1"])
    if export_fps is not None and export_fps != fps:
        command.extend(["-metadata", "comment=Uniform slow motion export"])
    if capture_tag:
        command.extend(["-metadata", f"com.android.capture.fps={fps}"])
    command.extend([
        "-movflags", "+faststart+use_metadata_tags", "-metadata", "golf_origin=SYNTHETIC", str(path),
    ])
    try:
        with subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL) as encoder:
            try:
                for index in range(frame_count):
                    time_s = index / fps
                    positions = position(time_s + exposure_samples)
                    center = position(np.array([time_s]))[0]
                    optical_center = optical_ball(center.reshape(1, 3))[0]
                    uv = optical_center[0] if optical_center is not None else None
                    levels = (base + fixed_pattern) * lighting * (1 + 0.04 * math.sin(35 * time_s))
                    levels += rng.normal(0.0, noise_sigma, (height, width))
                    frame = np.clip(levels, 0, 255).astype(np.uint8)
                    if reference:
                        for point in reference["reference_px"]:
                            cv2.drawMarker(frame, tuple(round(value) for value in point), 202,
                                           cv2.MARKER_CROSS, 13, 2, cv2.LINE_AA)
                    if distractor:
                        moving = (int(width * (0.68 - 0.26 * time_s)), int(height * (0.55 + 0.14 * time_s)))
                        cv2.ellipse(frame, moving, (15, 9), -22, 0, 360, 149, -1, cv2.LINE_AA)
                        cv2.ellipse(frame, (420, 227), (12, 4), 20, 0, 360, 194, -1, cv2.LINE_AA)
                    visible = ball_visible and (index - first_moving) not in occlusions
                    if visible:
                        _draw_ball(frame, optical_ball(positions), 27 if dark_ball else min(250, lighting * 233))
                    encoder.stdin.write(frame.tobytes())
                    if index not in drop_indices:
                        frame_truth.append({
                            "acquisition_index": index, "t_s": time_s, "point_px": uv.tolist() if uv is not None else None,
                            "point_m": (center - tee)[:2].tolist(),
                            "rendered": bool(visible and uv is not None and 0 <= uv[0] < width and 0 <= uv[1] < height),
                        })
            finally:
                encoder.stdin.close()
            if encoder.wait() != 0:
                raise VisionError("FFmpeg n’a pas pu encoder le jeu optique synthétique.")
    except OSError as error:
        raise VisionError("L’encodeur FFmpeg du générateur synthétique est indisponible.") from error
    truth = {
        "version": VERSION, "seed": seed, "has_shot": not stationary and ball_visible and speed_m_s > 0,
        "speed_m_s": 0.0 if stationary else speed_m_s,
        "angle_deg": None if stationary else angle_deg,
        "departure_s": None if stationary else departure,
        "fps": fps, "export_fps": export_fps, "capture_tag": capture_tag,
        "camera_matrix": matrix.tolist(), "distortion": distortion.tolist(),
        "rvec": cv2.Rodrigues(rotation)[0].ravel().tolist(), "tvec": translation.tolist(),
        "square_mm": SQUARE_M * 1000, "tee_plane_m": tee[:2].tolist(),
        "noise_sigma": noise_sigma, "exposure_s": exposure, "lighting": lighting,
        "dark_ball": dark_ball, "distractor": distractor, "ball_visible": ball_visible,
        "perspective_deg": perspective_deg, "calibration_scale_error": calibration_scale_error,
        "occlusions": list(occlusions), "dropped_frames": list(dropped_frames),
        "samples": frame_truth,
    }
    manifest_path = output_dir / "manifest.json"
    fixture = {
        "source": "synthetic", "file": str(path), "intrinsic_images": intrinsic_paths, "pose_image": str(pose_path),
        "calibration_args": {
            "cols": BOARD_COLS, "rows": BOARD_ROWS, "square_mm": 1000 * SQUARE_M * (1 + calibration_scale_error),
            "tee_px": tee_uv.tolist(), "target_right": True, "ball_diameter_mm": BALL_DIAMETER_M * 1000,
        },
        "timing_mode": "capture_fps" if export_fps else "native",
        "capture_fps": fps if export_fps else None,
        "reference_plane": reference,
        "truth": truth, "manifest": str(manifest_path),
    }
    manifest_path.write_text(json.dumps(fixture, indent=2, allow_nan=False), encoding="utf-8")
    return fixture


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--seed", type=int, default=1701)
    parser.add_argument("--fps", type=int, default=240)
    parser.add_argument("--speed", type=float, default=43)
    parser.add_argument("--angle", type=float, default=15)
    parser.add_argument("--stationary", action="store_true")
    parser.add_argument("--no-ball", action="store_true")
    parser.add_argument("--reference", action="store_true")
    parser.add_argument("--capture-tag", action="store_true")
    parser.add_argument("--export-fps", type=int)
    parser.add_argument("--drop-frame", type=int, action="append", default=[])
    parser.add_argument("--codec", choices=("h264", "hevc"), default="h264")
    parser.add_argument("--extension", choices=(".mov", ".mp4"), default=".mp4")
    args = parser.parse_args()
    fixture = generate_dataset(args.output_dir, seed=args.seed, fps=args.fps,
                               speed_m_s=args.speed, angle_deg=args.angle, stationary=args.stationary,
                               ball_visible=not args.no_ball, reference_markers=args.reference, export_fps=args.export_fps,
                               dropped_frames=tuple(args.drop_frame), codec=args.codec, extension=args.extension,
                               capture_tag=args.capture_tag)
    print(fixture["manifest"])


if __name__ == "__main__":
    main()
