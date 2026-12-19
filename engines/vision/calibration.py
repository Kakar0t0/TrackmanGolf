"""Intrinsics from multiple checkerboards and metric pose of a flight plane."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Sequence

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from . import VisionError
from .media import MAX_PIXELS

VERSION = "checkerboard-plane/1.0"
PLANAR_VERSION = "reference-plane/1.0"
MIN_VIEWS = 5
MAX_VIEWS = 18
MAX_CALIBRATION_BYTES = 16 * 1024**2


def load_gray(path: Path) -> np.ndarray:
    path = Path(path)
    if not path.is_file() or path.stat().st_size > MAX_CALIBRATION_BYTES:
        raise VisionError("Chaque photo de calibration doit être présente et peser au plus 16 Mio.")
    try:
        with Image.open(path) as image:
            width, height = image.size
            if image.format not in {"JPEG", "PNG", "WEBP"} or getattr(image, "n_frames", 1) != 1:
                raise VisionError("Utilisez des photos fixes JPEG, PNG ou WebP pour le damier.")
            if not (64 <= width <= 4096 and 64 <= height <= 4096 and width * height <= MAX_PIXELS):
                raise VisionError("Les dimensions d’une photo de calibration sont hors limites.")
            return np.asarray(ImageOps.exif_transpose(image).convert("L"))
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError) as error:
        if isinstance(error, VisionError):
            raise
        raise VisionError("Une photo de calibration est illisible.") from error


def object_points(cols: int, rows: int, square_m: float) -> np.ndarray:
    points = np.zeros((cols * rows, 3), dtype=np.float32)
    points[:, :2] = np.mgrid[:cols, :rows].T.reshape(-1, 2) * square_m
    return points


def _find_corners(image: np.ndarray, cols: int, rows: int) -> np.ndarray | None:
    scale = min(1.0, 1700.0 / max(image.shape))
    gray = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else image
    flags = cv2.CALIB_CB_NORMALIZE_IMAGE | cv2.CALIB_CB_EXHAUSTIVE | cv2.CALIB_CB_ACCURACY
    found, corners = cv2.findChessboardCornersSB(gray, (cols, rows), flags=flags)
    if not found:
        return None
    if scale < 1:
        # cv.resize uses pixel-center coordinates. Map them back to the full sensor grid.
        corners = ((corners + 0.5) / scale - 0.5).astype(np.float32)
        criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_MAX_ITER, 25, 0.005)
        cv2.cornerSubPix(image, corners, (5, 5), (-1, -1), criteria)
    return corners


def _pose_corners(corners: np.ndarray, cols: int, rows: int, target_right: bool) -> np.ndarray:
    grid = corners.reshape(rows, cols, 2)
    row_down = float(np.mean(grid[-1, :, 1] - grid[0, :, 1]))
    col_right = float(np.mean(grid[:, -1, 0] - grid[:, 0, 0]))
    if abs(row_down) < 20.0 or abs(col_right) < 30.0:
        raise VisionError("Photographiez le damier de pose à l’horizontale, avec son bord long vers la cible.")
    if row_down > 0:
        grid = grid[::-1]
    if (col_right > 0) != target_right:
        grid = grid[:, ::-1]
    return np.ascontiguousarray(grid.reshape(-1, 1, 2))


def _camera(calibration: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    try:
        matrix = np.asarray(calibration["camera_matrix"], dtype=float).reshape(3, 3)
        distortion = np.asarray(calibration["distortion"], dtype=float).ravel()
        rvec = np.asarray(calibration["rvec"], dtype=float).reshape(3, 1)
        tvec = np.asarray(calibration["tvec"], dtype=float).reshape(3, 1)
    except (KeyError, ValueError, TypeError) as error:
        raise VisionError("Les paramètres de la calibration sont incomplets.") from error
    if len(distortion) not in {4, 5, 8, 12, 14} or not all(
        np.isfinite(array).all() for array in (matrix, distortion, rvec, tvec)
    ) or not (matrix[0, 0] > 0 and matrix[1, 1] > 0):
        raise VisionError("Les paramètres de la calibration sont invalides.")
    return matrix, distortion, rvec, tvec


def pixels_to_plane(points_px: Sequence[Sequence[float]] | np.ndarray, calibration: dict,
                    *, relative_to_tee: bool = True) -> np.ndarray:
    """Unproject display pixels to the plane z=0. Absolute coordinates are board-relative."""
    if calibration.get("model") == "homography":
        world = _homography(points_px, calibration["image_to_plane"])
        if relative_to_tee:
            world -= calibration["tee_plane_m"]
        return world
    matrix, distortion, rvec, tvec = _camera(calibration)
    points = np.asarray(points_px, dtype=float).reshape(-1, 1, 2)
    if len(points) == 0:
        return np.empty((0, 2))
    if not np.isfinite(points).all():
        raise VisionError("Les points pixels sont invalides.")
    normalized = cv2.undistortPoints(points, matrix, distortion).reshape(-1, 2)
    rays_camera = np.column_stack((normalized, np.ones(len(points))))
    rotation, _ = cv2.Rodrigues(rvec)
    origin = (-rotation.T @ tvec).ravel()
    rays_world = rays_camera @ rotation
    if np.any(np.abs(rays_world[:, 2]) < 0.22):
        raise VisionError("Un rayon de caméra rase le plan calibré.")
    distance = -origin[2] / rays_world[:, 2]
    if np.any(distance <= 0):
        raise VisionError("Un point n’est pas dans la partie visible du plan calibré.")
    world = origin[:2] + rays_world[:, :2] * distance[:, None]
    if relative_to_tee:
        world -= np.asarray(calibration["tee_plane_m"], dtype=float)
    return world


def plane_to_pixels(points_m: Sequence[Sequence[float]] | np.ndarray, calibration: dict,
                    *, relative_to_tee: bool = True) -> np.ndarray:
    points = np.asarray(points_m, dtype=float).reshape(-1, 2)
    if relative_to_tee:
        points = points + np.asarray(calibration["tee_plane_m"], dtype=float)
    if calibration.get("model") == "homography":
        return _homography(points, calibration["plane_to_image"])
    matrix, distortion, rvec, tvec = _camera(calibration)
    projected, _ = cv2.projectPoints(np.column_stack((points, np.zeros(len(points)))), rvec, tvec, matrix, distortion)
    return projected.reshape(-1, 2)


def _rms(points: np.ndarray, reference: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.sum((points.reshape(-1, 2) - reference.reshape(-1, 2)) ** 2, axis=1))))


def _homography(points: Sequence[Sequence[float]] | np.ndarray, matrix: Sequence[Sequence[float]]) -> np.ndarray:
    points = np.asarray(points, dtype=float).reshape(-1, 2)
    transform = np.asarray(matrix, dtype=float)
    mapped = np.column_stack((points, np.ones(len(points)))) @ transform.T
    scale = mapped[:, 2]
    if not np.isfinite(mapped).all() or np.any(scale <= 1e-8):
        raise VisionError("La projection sort du domaine stable de cette calibration.")
    return mapped[:, :2] / scale[:, None]


def calibrate_plane(
    metadata: dict, reference_px: Sequence[Sequence[float]], tee_px: Sequence[float],
    *, width_mm: float, height_mm: float, target_right: bool, ball_diameter_mm: float,
) -> dict:
    """Map a measured rectangle in the vertical flight plane to local metric axes."""
    width, height = (metadata[key] for key in ("width", "height"))
    image = np.asarray(reference_px, dtype=float)
    tee = np.asarray(tee_px, dtype=float)
    if (image.shape != (4, 2) or tee.shape != (2,) or not np.isfinite(image).all()
            or not np.isfinite(tee).all() or np.any(image < 0) or np.any(tee < 0)
            or np.any(image >= [width, height]) or np.any(tee >= [width, height])):
        raise VisionError("Placez les quatre repères et le centre de départ dans l’image originale.")
    if not all(math.isfinite(value) for value in (width_mm, height_mm, ball_diameter_mm)) or not (
        50 <= width_mm <= 6000 and 50 <= height_mm <= 6000 and 35 <= ball_diameter_mm <= 55
    ):
        raise VisionError("Vérifiez les dimensions mesurées du rectangle et le diamètre de la balle.")
    polygon = image.astype(np.float32)
    mid_top, mid_bottom = image[:2].mean(axis=0), image[2:].mean(axis=0)
    mid_left, mid_right = image[[0, 3]].mean(axis=0), image[1:3].mean(axis=0)
    area = float(cv2.contourArea(polygon, oriented=True))
    edges = np.linalg.norm(np.roll(image, -1, axis=0) - image, axis=1)
    if (area < max(400.0, 0.003 * width * height) or not cv2.isContourConvex(polygon)
            or min(edges) < 20.0 or mid_top[1] >= mid_bottom[1] or mid_left[0] >= mid_right[0]):
        raise VisionError("Choisissez quatre coins bien espacés dans l’ordre indiqué. Le rectangle doit être suffisamment grand et visible.")
    w, h = width_mm / 1000, height_mm / 1000
    reference_m = np.array([[0, h], [w, h], [w, 0], [0, 0]], dtype=np.float32)
    if not target_right:
        reference_m[:, 0] = w - reference_m[:, 0]
    forward = cv2.getPerspectiveTransform(polygon, reference_m)
    inverse = cv2.getPerspectiveTransform(reference_m, polygon)
    # Normalize both denominators to be positive near the reference.
    for matrix, point in ((forward, image.mean(axis=0)), (inverse, reference_m.mean(axis=0))):
        denominator = float(matrix[2] @ [*point, 1.0])
        if abs(denominator) < 1e-8:
            raise VisionError("La perspective du rectangle ne permet pas un calcul stable.")
        matrix /= denominator
    corners = np.array([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]])
    denominator = np.column_stack((corners, np.ones(4))) @ forward[2]
    if np.min(denominator) < 0.25 or np.max(denominator) > 4:
        raise VisionError("Le repère est trop oblique ou trop loin de la zone à mesurer. Replacez la caméra de profil.")
    tee_m = _homography([tee], forward)[0]
    distance_outside = np.maximum(0, np.maximum(-tee_m, tee_m - [w, h]))
    if np.any(distance_outside > 1.5 * np.array([w, h])):
        raise VisionError("Le départ est trop éloigné des repères. Utilisez un rectangle proche de la trajectoire.")
    diameter = ball_diameter_mm / 1000
    edges_px = _homography([tee_m - [diameter / 2, 0], tee_m + [diameter / 2, 0]], inverse)
    ball_span = float(np.linalg.norm(edges_px[1] - edges_px[0]))
    if ball_span < 4:
        raise VisionError("La balle occupe moins de 4 pixels à cette distance. Rapprochez le téléphone.")
    return {
        "version": PLANAR_VERSION, "model": "homography", "width": width, "height": height,
        "rotation_deg": metadata.get("rotation_deg", 0), "reference_px": image.tolist(),
        "reference_mm": [width_mm, height_mm], "image_to_plane": forward.tolist(), "plane_to_image": inverse.tolist(),
        "tee_px": tee.tolist(), "tee_plane_m": tee_m.tolist(), "target_right": target_right,
        "ball_diameter_mm": ball_diameter_mm, "reprojection_rmse_px": None, "pose_rmse_px": None,
        "quality": {"valid": True, "ball_span_px": ball_span, "annotation_floor_px": 2.0},
    }


def calibrate(intrinsic_images: list[Path], pose_image: Path, *, cols: int, rows: int,
              square_mm: float, tee_px: tuple[float, float], target_right: bool = True,
              ball_diameter_mm: float = 42.67) -> dict:
    """Calibrate a locked camera mode and a horizontally aligned, vertical checkerboard."""
    if type(cols) is not int or type(rows) is not int or not (5 <= cols <= 16 and 4 <= rows < cols):
        raise VisionError("Indiquez les coins intérieurs du damier, avec au moins 5 colonnes et 4 rangées.")
    if not math.isfinite(square_mm) or not 8 <= square_mm <= 120:
        raise VisionError("La longueur réelle d’une case doit être entre 8 et 120 mm.")
    if not math.isfinite(ball_diameter_mm) or not 20 <= ball_diameter_mm <= 55:
        raise VisionError("Le diamètre de la balle doit être entre 20 et 55 mm.")
    if not MIN_VIEWS <= len(intrinsic_images) <= MAX_VIEWS:
        raise VisionError(f"Importez entre {MIN_VIEWS} et {MAX_VIEWS} vues différentes du damier.")
    pose = load_gray(pose_image)
    height, width = pose.shape
    if not (len(tee_px) == 2 and np.isfinite(tee_px).all()
            and 0 <= tee_px[0] < width and 0 <= tee_px[1] < height):
        raise VisionError("Cliquez sur le centre de départ de la balle dans la photo de pose.")
    pose_corners = _find_corners(pose, cols, rows)
    if pose_corners is None:
        raise VisionError("Le damier de pose n’est pas détecté. Vérifiez le nombre de coins intérieurs.")
    pose_corners = _pose_corners(pose_corners, cols, rows, target_right)
    pattern = object_points(cols, rows, square_mm / 1000)
    corners = []
    accepted_views = []
    skipped_views = []
    for index, image_path in enumerate(intrinsic_images):
        gray = load_gray(image_path)
        if gray.shape != pose.shape:
            raise VisionError("Toutes les photos doivent avoir la résolution et l’orientation de la capture vidéo.")
        image_corners = _find_corners(gray, cols, rows)
        if image_corners is None:
            skipped_views.append({"index": index, "reason": "pattern_not_found"})
            continue
        if any(min(_rms(image_corners, other), _rms(image_corners, other[::-1])) < 0.02 * min(width, height)
               for other in corners):
            skipped_views.append({"index": index, "reason": "duplicate_pose"})
            continue
        corners.append(image_corners)
        accepted_views.append(index)
    if len(corners) < MIN_VIEWS:
        raise VisionError(f"Il faut au moins {MIN_VIEWS} vues nettes détectées et suffisamment différentes.")
    centers = np.array([points.mean(axis=0).ravel() for points in corners])
    if np.ptp(centers[:, 0]) < 0.12 * width or np.ptp(centers[:, 1]) < 0.10 * height:
        raise VisionError("Répartissez le damier au centre et vers les bords pour mieux estimer la distorsion.")
    try:
        intrinsic_rms, matrix, distortion, rotations, translations = cv2.calibrateCamera(
            [pattern] * len(corners), corners, (width, height), None, None,
            flags=cv2.CALIB_FIX_K3,
        )
        solved, rvec, tvec = cv2.solvePnP(pattern, pose_corners, matrix, distortion)
    except cv2.error as error:
        raise VisionError("La géométrie des vues ne permet pas de calibrer la caméra.") from error
    if not solved or not 0 <= intrinsic_rms <= 1.5:
        raise VisionError("L’erreur de reprojection est trop élevée. Remplacez les images floues.")
    normals = np.array([cv2.Rodrigues(vector)[0][:, 2] for vector in rotations])
    if float(np.min(normals @ normals.T)) > math.cos(math.radians(18)):
        raise VisionError("Inclinez le damier différemment dans plusieurs vues pour estimer la focale.")
    fx, fy = matrix[0, 0], matrix[1, 1]
    if not (0.25 * width <= fx <= 4 * width and 0.25 * width <= fy <= 4 * width
            and 0.88 <= fx / fy <= 1.14
            and 0.2 * width <= matrix[0, 2] <= 0.8 * width
            and 0.2 * height <= matrix[1, 2] <= 0.8 * height):
        raise VisionError("La focale calculée est instable. Ajoutez des vues inclinées et bien réparties.")
    projected, _ = cv2.projectPoints(pattern, rvec, tvec, matrix, distortion)
    pose_rms = _rms(projected, pose_corners)
    rotation, _ = cv2.Rodrigues(rvec)
    if not (pose_rms <= 1.5 and float(tvec[2, 0]) > 0 and abs(float(rotation[2, 2])) >= 0.7):
        raise VisionError("La caméra doit être latérale et le damier de pose net, vertical et parallèle au vol.")
    per_view_rms = []
    for observed, view_rvec, view_tvec in zip(corners, rotations, translations):
        projected_view, _ = cv2.projectPoints(pattern, view_rvec, view_tvec, matrix, distortion)
        per_view_rms.append(_rms(projected_view, observed))
    result = {
        "version": VERSION,
        "width": width,
        "height": height,
        "camera_matrix": matrix.tolist(),
        "distortion": distortion.ravel().tolist(),
        "rvec": rvec.ravel().tolist(),
        "tvec": tvec.ravel().tolist(),
        "tee_px": [float(value) for value in tee_px],
        "target_right": target_right,
        "ball_diameter_mm": ball_diameter_mm,
        "reprojection_rmse_px": float(intrinsic_rms),
        "pose_rmse_px": pose_rms,
        "quality": {
            "valid": True,
            "accepted_views": accepted_views,
            "skipped_views": skipped_views,
            "per_view_rmse_px": per_view_rms,
            "plane_view_cosine": abs(float(rotation[2, 2])),
        },
        "board": {"cols": cols, "rows": rows, "square_mm": square_mm},
    }
    tee = pixels_to_plane([tee_px], result, relative_to_tee=False)[0]
    result["tee_plane_m"] = tee.tolist()
    diameter = ball_diameter_mm / 1000
    bounds = plane_to_pixels([(-diameter / 2, 0), (diameter / 2, 0)], result)
    ball_span = float(np.linalg.norm(bounds[1] - bounds[0]))
    if ball_span < 4:
        raise VisionError("La balle occupe moins de 4 pixels à cette distance. Rapprochez le téléphone.")
    result["quality"]["ball_span_px"] = ball_span
    return result
