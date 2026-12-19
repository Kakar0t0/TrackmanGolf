from math import pi

import numpy as np
import pytest
from PIL import Image

from engines.vision import VisionError
from engines.vision.calibration import calibrate_plane, load_gray, pixels_to_plane, plane_to_pixels


def test_perspective_and_distortion_roundtrip_in_metric_plane():
    calibration = {
        "camera_matrix": [[801, 0, 470], [0, 798, 270], [0, 0, 1]],
        "distortion": [-0.12, 0.04, 0.001, -0.003, 0],
        "rvec": [pi - 0.17, 0.15, -0.25],
        "tvec": [-0.35, 0.12, 2.8],
        "tee_plane_m": [-0.54, 0.16],
    }
    positions = np.array([[0, 0], [0.1, 0.2], [0.5, 0.5], [1.32, 0.78]])
    pixels = plane_to_pixels(positions, calibration)
    np.testing.assert_allclose(pixels_to_plane(pixels, calibration), positions, atol=1e-5)
    np.testing.assert_allclose(pixels_to_plane(pixels, calibration, relative_to_tee=False),
                               positions + calibration["tee_plane_m"], atol=1e-5)


def test_calibration_photo_coordinates_use_exif_orientation(tmp_path):
    path = tmp_path / "pose.jpg"
    image = Image.new("L", (80, 68), 105)
    exif = image.getexif()
    exif[274] = 6
    image.save(path, exif=exif)
    assert load_gray(path).shape == (80, 68)


def test_reference_plane_recovers_metric_rectangle_and_direction():
    corners = [[180, 95], [700, 112], [685, 385], [190, 392]]
    metadata = {"width": 960, "height": 540, "rotation_deg": 0}
    for target_right in (False, True):
        camera = calibrate_plane(metadata, corners, [230, 355], width_mm=1800, height_mm=950,
                                 target_right=target_right, ball_diameter_mm=42.67)
        assert camera["reprojection_rmse_px"] is None and camera["pose_rmse_px"] is None
        left, right = (0, 1.8) if target_right else (1.8, 0)
        np.testing.assert_allclose(pixels_to_plane(corners, camera, relative_to_tee=False),
                                   [[left, 0.95], [right, 0.95], [right, 0], [left, 0]], atol=1e-6)
        np.testing.assert_allclose(plane_to_pixels([[0, 0]], camera), [[230, 355]], atol=1e-6)
    with pytest.raises(VisionError, match="quatre coins"):
        calibrate_plane(metadata, corners[::-1], [230, 355], width_mm=1800, height_mm=950,
                        target_right=True, ball_diameter_mm=42.67)
