import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest

from engines.vision import AnalysisCancelled, VisionError
from engines.vision.analysis import analyze_video, refit
from engines.vision.calibration import calibrate
from engines.vision import media
from engines.vision.media import binary, extract_frame, iter_frames, probe_video
from tools.synthetic.generator import generate_dataset

pytestmark = [pytest.mark.scientific, pytest.mark.media]


def _calibrate(fixture):
    return calibrate(fixture["intrinsic_images"], fixture["pose_image"], **fixture["calibration_args"])


@pytest.fixture(scope="module")
def optical_sample(tmp_path_factory):
    fixture = generate_dataset(tmp_path_factory.mktemp("optical"))
    calibration = _calibrate(fixture)
    result = analyze_video(Path(fixture["file"]), calibration, timing_mode="native")
    return fixture, calibration, result


def test_checkerboard_intrinsics_pose_and_metric_scale(optical_sample):
    fixture, calibration, _ = optical_sample
    expected = fixture["truth"]["camera_matrix"]
    actual = calibration["camera_matrix"]
    assert calibration["quality"]["valid"]
    assert len(calibration["quality"]["accepted_views"]) == 8
    assert calibration["reprojection_rmse_px"] < 0.20
    assert calibration["pose_rmse_px"] < 0.35
    assert actual[0][0] == pytest.approx(expected[0][0], rel=0.01)
    assert actual[1][1] == pytest.approx(expected[1][1], rel=0.01)
    assert calibration["tee_plane_m"] == pytest.approx(fixture["truth"]["tee_plane_m"], abs=0.006)
    json.dumps(calibration, allow_nan=False)


def test_launch_is_projected_and_traceable_on_original_frames(optical_sample):
    fixture, _, result = optical_sample
    truth = fixture["truth"]
    launch = result["launch"]
    assert result["status"] == "ok", result["reason"]
    assert result["quality"]["projected"]
    assert result["metadata"]["tags"]["container"]["golf_origin"] == "SYNTHETIC"
    assert launch["speed_m_s"] == pytest.approx(truth["speed_m_s"], rel=0.025)
    assert launch["angle_deg"] == pytest.approx(truth["angle_deg"], abs=1.0)
    assert launch["departure_s"] == pytest.approx(truth["departure_s"], abs=1 / 240)
    assert launch["departure_interval_s"][0] <= truth["departure_s"] <= launch["departure_interval_s"][1]
    accepted = [frame for frame in result["frames"] if frame["accepted"]]
    assert len(accepted) == result["quality"]["usable_frames"] >= 7
    frame = accepted[2]
    png = extract_frame(Path(fixture["file"]), frame["index"])
    decoded = cv2.imdecode(np.frombuffer(png, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    assert decoded.shape == (result["metadata"]["height"], result["metadata"]["width"])
    assert np.linalg.norm(np.asarray(frame["point_px"]) - truth["samples"][frame["index"]]["point_px"]) < 2.0
    assert frame["residual_m"] is not None
    json.dumps(result, allow_nan=False)


def test_preliminary_mp4_tracks_in_original_pixels_without_physical_time(optical_sample):
    fixture, _, _ = optical_sample
    result = analyze_video(Path(fixture["file"]))
    truth = fixture["truth"]
    assert result["status"] == "ok", result["reason"]
    assert result["launch"] is None
    assert result["metadata"]["format"] == "MP4"
    assert result["metadata"]["presentation_fps"] == pytest.approx(240)
    assert result["metadata"]["physical_fps"] is None
    assert result["metadata"]["timing_state"] == "needs_input"
    assert result["metadata"]["processing_indicated"]
    departure = result["observed"]["departure_frame"]
    assert departure == pytest.approx(truth["departure_s"] * 240, abs=1.5)
    assert result["observed"]["distance_px"] > 100
    accepted = [frame for frame in result["frames"] if frame["accepted"]]
    assert len(accepted) >= 7
    for frame in accepted:
        expected = truth["samples"][frame["index"]]["point_px"]
        np.testing.assert_allclose(frame["point_px"], expected, atol=2.2)
        assert frame["step_px"] > 0
        assert frame["t_s"] is None and frame["point_m"] is None
    json.dumps(result, allow_nan=False)


def test_missing_source_pts_still_decode_pixels_without_a_clock(optical_sample, monkeypatch):
    fixture, _, _ = optical_sample
    original_probe = media._probe

    def omit_source_pts(path, arguments, cancelled, timeout=60):
        response = original_probe(path, arguments, cancelled, timeout)
        if "-show_frames" in arguments:
            response["frames"][3].pop("pts")
        else:
            response["streams"][0].pop("avg_frame_rate")
            response["streams"][0].pop("duration")
            response["format"].pop("duration")
        return response

    monkeypatch.setattr(media, "_probe", omit_source_pts)
    result = analyze_video(Path(fixture["file"]))
    assert result["status"] == "ok", result["reason"]
    assert result["frames"][3]["pts_s"] is None
    assert result["metadata"]["missing_pts"] == 1
    assert result["metadata"]["duration_s"] is None and result["metadata"]["nominal_fps"] is None
    assert result["metadata"]["timing_state"] == "unusable" and not result["metadata"]["timing_options"]
    assert result["launch"] is None
    assert result["automatic"]["angle_deg"] == pytest.approx(fixture["truth"]["angle_deg"], abs=3)
    assert "estimated_fps" not in result["automatic"]
    assert all(frame["t_s"] is None for frame in result["frames"])
    with pytest.raises(VisionError, match="Il manque des horodatages"):
        probe_video(Path(fixture["file"]), timing_mode="native")


def test_manual_correction_reestimates_without_mutating_original(optical_sample):
    _, calibration, result = optical_sample
    accepted = [frame for frame in result["frames"] if frame["accepted"]]
    target = accepted[2]
    index = target["index"]
    x, y = target["point_px"]
    dropped = accepted[4]["index"]
    edited = refit(result, calibration, {index: (x, y + 0.6), dropped: None})
    assert edited["status"] == "ok", edited["reason"]
    assert edited["quality"]["manual_corrections"] == 2
    assert edited["frames"][index]["point_px"] == [x, y + 0.6]
    assert edited["frames"][dropped]["point_px"] is None
    assert not edited["frames"][dropped]["accepted"]
    assert result["frames"][index]["point_px"] == [x, y]
    assert result["frames"][dropped]["accepted"]
    json.dumps(edited, allow_nan=False)


def test_reject_duplicate_calibration_poses(optical_sample):
    fixture, _, _ = optical_sample
    with pytest.raises(VisionError, match="suffisamment différentes"):
        calibrate([fixture["intrinsic_images"][0]] * 5, fixture["pose_image"], **fixture["calibration_args"])


def test_cancel_after_decode_progress(optical_sample):
    fixture, calibration, _ = optical_sample
    fraction = 0.0

    def progress(update):
        nonlocal fraction
        fraction = update

    with pytest.raises(AnalysisCancelled):
        analyze_video(Path(fixture["file"]), calibration, timing_mode="native",
                      progress=progress, cancelled=lambda: fraction > 0.23)


def test_empty_capture_stays_unavailable(tmp_path, optical_sample):
    _, calibration, _ = optical_sample
    fixture = generate_dataset(tmp_path, fps=30, ball_visible=False, distractor=True)
    result = analyze_video(Path(fixture["file"]), calibration, timing_mode="native")
    assert result["status"] == "insufficient_data"
    assert result["reason_code"] in {"tee_contrast", "no_departure"}
    assert result["launch"] is None
    assert result["quality"]["usable_frames"] == 0
    pixels = analyze_video(Path(fixture["file"]))
    assert pixels["status"] == "insufficient_data"
    assert pixels["observed"] is None and pixels["quality"]["usable_frames"] == 0


def test_no_coherent_pixel_detection_reports_failure(tmp_path):
    fixture = generate_dataset(tmp_path, fps=30, speed_m_s=73, angle_deg=11)
    result = analyze_video(Path(fixture["file"]))
    assert result["status"] == "insufficient_data"
    assert result["reason_code"] == "inadequate_track"
    event = result["quality"]["departure_candidate"]
    assert event["interval_frames"] == [9, 10]
    assert result["frames"][9]["stationary_point_px"] == event["start_px"]
    assert not result["observed"] and not any(item["accepted"] for item in result["frames"])
    assert result["reason"] and result["launch"] is None
    assert len(result["frames"]) == len(fixture["truth"]["samples"])


def test_embedded_slow_export_reconstructs_capture_speed(tmp_path, optical_sample):
    _, calibration, _ = optical_sample
    fixture = generate_dataset(tmp_path, fps=120, export_fps=30, speed_m_s=43)
    pixels = analyze_video(Path(fixture["file"]))
    assert pixels["observed"] and pixels["launch"] is None
    assert pixels["metadata"]["presentation_fps"] == pytest.approx(30)
    assert pixels["metadata"]["slow_motion_indicated"]
    assert pixels["metadata"]["timing_options"] == ["capture_fps"]
    assert pixels["metadata"]["physical_fps"] is None
    with pytest.raises(VisionError, match="évoquent un ralenti"):
        analyze_video(Path(fixture["file"]), calibration, timing_mode="native")
    result = analyze_video(Path(fixture["file"]), calibration, timing_mode="capture_fps", capture_fps=120)
    assert result["status"] == "ok", result["reason"]
    assert result["metadata"]["nominal_fps"] == pytest.approx(30)
    assert result["metadata"]["physical_fps"] == pytest.approx(120)
    assert result["launch"]["speed_m_s"] == pytest.approx(43.0, rel=0.03)


def test_ascending_approach_estimates_angle_at_departure(tmp_path):
    fixture = generate_dataset(tmp_path, fps=60, speed_m_s=15, angle_deg=25, perspective_deg=-20)
    calibration = _calibrate(fixture)
    result = analyze_video(Path(fixture["file"]), calibration, timing_mode="native")
    assert result["status"] == "ok", result["reason"]
    assert result["quality"]["fit_model"] == "gravity_adjusted"
    assert result["launch"]["angle_deg"] == pytest.approx(25, abs=1.0)


def test_vfr_mov_hevc_preserves_decoded_frames_and_pts(tmp_path, optical_sample):
    _, calibration, _ = optical_sample
    fixture = generate_dataset(
        tmp_path, fps=240, dropped_frames=(1, 3), codec="hevc", extension=".mov",
        speed_m_s=33, angle_deg=17,
    )
    pixels = analyze_video(Path(fixture["file"]))
    assert pixels["status"] == "ok", pixels["reason"]
    assert pixels["metadata"]["format"] == "MOV"
    assert pixels["metadata"]["variable_frame_rate"]
    assert pixels["metadata"]["timing_options"] == ["native"]
    assert all(frame["t_s"] is None for frame in pixels["frames"])
    assert pixels["launch"] is None and pixels["automatic"]["reason_code"] == "clock_unknown"
    result = analyze_video(Path(fixture["file"]), calibration, timing_mode="native")
    assert result["metadata"]["variable_frame_rate"]
    assert result["metadata"]["codec"] == "hevc"
    assert result["metadata"]["tags"]["container"]["golf_origin"] == "SYNTHETIC"
    assert result["metadata"]["frame_count"] == len(fixture["truth"]["samples"])
    assert result["status"] == "ok", result["reason"]
    assert result["launch"]["speed_m_s"] == pytest.approx(33.0, rel=0.03)
    with pytest.raises(VisionError, match="varie"):
        probe_video(Path(fixture["file"]), timing_mode="capture_fps", capture_fps=240)


def test_automatic_launch_on_real_vfr_file_with_capture_hint(tmp_path):
    fixture = generate_dataset(tmp_path, fps=240, dropped_frames=(1, 3), speed_m_s=33,
                               angle_deg=17, capture_tag=True, extension=".mov")
    result = analyze_video(Path(fixture["file"]))
    assert result["metadata"]["variable_frame_rate"]
    assert result["automatic"]["estimated_fps"] == pytest.approx(240)
    assert result["launch"]["speed_m_s"] == pytest.approx(33, rel=0.1)
    assert result["quality"]["indicator"] == "limited"
    for frame, expected in zip(result["frames"], fixture["truth"]["samples"], strict=True):
        assert frame["estimated_t_s"] == pytest.approx(expected["t_s"])
        assert frame["t_s"] is None


def test_rotated_video_keeps_matching_probe_decode_orientation(tmp_path, optical_sample):
    fixture, _, _ = optical_sample
    rotated_path = tmp_path / "rotated.mov"
    subprocess.run(
        [binary("ffmpeg"), "-v", "error", "-display_rotation:v:0", "90", "-i", fixture["file"],
         "-map", "0:v:0", "-c", "copy", str(rotated_path)],
        check=True,
    )
    original = probe_video(Path(fixture["file"]), timing_mode="native")
    rotated = probe_video(rotated_path, timing_mode="native")
    np.testing.assert_allclose(original.pts_s, rotated.pts_s)
    assert rotated.metadata["rotation_deg"] == 90
    frames = iter_frames(rotated_path, rotated)
    try:
        gray = next(frames)
    finally:
        frames.close()
    png = cv2.imdecode(np.frombuffer(extract_frame(rotated_path, 0), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    assert gray.shape == png.shape == (960, 540)
    assert np.mean(np.abs(gray.astype(float) - png)) < 3.0


def test_corrupt_video_and_mismatched_calibration_report_clear_error(tmp_path, optical_sample):
    fixture, calibration, _ = optical_sample
    broken = tmp_path / "broken.mov"
    broken.write_bytes(b"not a movie")
    with pytest.raises(VisionError, match="illisible"):
        analyze_video(broken, calibration, timing_mode="native")
    with pytest.raises(VisionError, match="résolution"):
        analyze_video(Path(fixture["file"]), calibration | {"width": 100}, timing_mode="native")
