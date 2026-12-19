from pathlib import Path

import numpy as np
import pytest

from engines.vision import VisionError, media
from engines.vision.media import physical_timestamps


@pytest.mark.parametrize("rate", [30, 60, 120, 240])
def test_native_timing_preserves_physical_frame_intervals(rate):
    pts = 3.2 + np.arange(12) / rate
    times, variable, physical_fps = physical_timestamps(pts, 1 / 96000, "native", None)
    np.testing.assert_allclose(times, np.arange(12) / rate, atol=1e-12)
    assert not variable
    assert physical_fps == pytest.approx(rate)


def test_slow_export_uses_capture_rate_only_when_attested():
    pts = np.arange(8) / 30
    times, _, rate = physical_timestamps(pts, 1 / 30, "capture_fps", 240)
    np.testing.assert_allclose(times, np.arange(8) / 240)
    assert rate == pytest.approx(240)
    with pytest.raises(VisionError, match="chronologie"):
        physical_timestamps(pts, 1 / 30, "unknown", None)


def test_variable_capture_uses_discrete_pts_and_rejects_uniform_override():
    pts = np.array([4.0, 4.01, 4.02, 4.04, 4.07, 4.08, 4.09])
    times, variable, _ = physical_timestamps(pts, 1 / 90000, "native", None)
    assert variable
    np.testing.assert_allclose(times, pts - pts[0])
    with pytest.raises(VisionError, match="varie"):
        physical_timestamps(pts, 1 / 90000, "capture_fps", 240)


@pytest.mark.parametrize(
    "pts", [[0, 0.01, 0.01, 0.03], [0, 0.02, 0.01, 0.03], [0, 0.02, np.nan, 0.03], [0, 0.02, 0.03]],
)
def test_missing_or_non_monotonic_pts_are_rejected(pts):
    with pytest.raises(VisionError, match="horodatages"):
        physical_timestamps(np.array(pts), 1 / 90000, "native", None)


def test_android_capture_setting_is_a_hint_and_cannot_verify_the_clock(monkeypatch):
    def probe(_path, arguments, _cancelled):
        if "-show_frames" in arguments:
            return {"frames": [{"pts": index, "width": 640, "height": 360} for index in range(12)]}
        return {
            "streams": [{"codec_name": "h264", "width": 640, "height": 360, "time_base": "1/30"}],
            "format": {"duration": "0.4", "tags": {"com.android.capture.fps": "240"}},
        }

    monkeypatch.setattr(media, "_probe", probe)
    sample = media.inspect_video(Path("capture.mp4"))
    assert sample.metadata["capture_rate_hint"] == 240
    assert sample.metadata["presentation_fps"] == pytest.approx(30)
    assert sample.times_s is None and sample.metadata["physical_fps"] is None
    assert sample.metadata["timing_options"] == ["capture_fps"]
    with pytest.raises(VisionError, match="ralenti"):
        media.resolve_video_timing(sample, "native")
