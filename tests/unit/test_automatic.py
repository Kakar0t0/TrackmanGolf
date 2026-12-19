import numpy as np
import pytest

from engines.physics.clubs import REFERENCES, estimate_spin
from engines.vision.automatic import estimate_clock, estimate_launch
from engines.vision.pixels import _bright_references, _departure_only


def test_departure_requires_one_stable_reference_and_sustained_disappearance():
    yy, xx = np.indices((120, 160))
    background = np.full((120, 160), 100, np.uint8)
    background[((xx - 40) / 6) ** 2 + ((yy - 66) / 4) ** 2 <= 1] = 235
    assert not _bright_references(background[:100])  # 13 px exceeds 12% of the smaller dimension.
    ball = _bright_references(background)
    assert len(ball) == 1
    clear = [False] * 10 + [True] * 10
    assert _departure_only(ball, [clear])[1] == 10
    assert _departure_only(ball, [[False] * 10 + [True] * 3 + [False] * 7]) is None
    assert _departure_only(ball * 2, [clear, clear]) is None


def test_presentation_is_never_an_attested_capture_clock():
    pts = np.arange(10) / 240
    meta = dict(presentation_fps=240, nominal_fps=240, stream_fps=240)
    assert estimate_clock(meta, pts) is None
    original = dict(meta, camera_identified=True)
    assert estimate_clock(original, pts)[1] == "camera_high_rate"
    assert estimate_clock(dict(original, processing_indicated=True), pts) is None
    for extra in ({"editing_indicated": True}, {"repeated_pictures": True},
                  {"timing_error": "PTS"}, {"capture_rate_hint": 120}, {"slow_motion_indicated": True}):
        assert estimate_clock(original | extra, pts) is None
    assert estimate_clock(original, np.array([0, 1, 1, 3]) / 240) is None
    assert estimate_clock(original, np.array([0, 1, np.nan, 3]) / 240) is None


def test_configured_slow_and_variable_clocks_are_distinct():
    meta = dict(presentation_fps=30, capture_rate_hint=120, slow_motion_indicated=True)
    pts = np.arange(8) / 30
    times, source, _ = estimate_clock(meta, pts)
    assert source == "configured_slow"
    np.testing.assert_allclose(times, pts / 4)
    for extra in ({"variable_frame_rate": True}, {"processing_indicated": True}, {"capture_rate_hint": 100}):
        assert estimate_clock(meta | extra, pts) is None
    vfr = np.array([0, 1, 3, 5, 6, 7]) / 120
    times, source, _ = estimate_clock(dict(presentation_fps=120, capture_rate_hint=120), vfr)
    assert source == "configured_native"
    np.testing.assert_allclose(times, vfr)


@pytest.mark.parametrize("category", ["DRIVER", "WOOD", "HYBRID", "IRON", "WEDGE"])
def test_reference_needs_an_observed_launch_in_domain(category):
    assert not estimate_spin(category, None)
    reference = REFERENCES[category]
    def estimate(fraction):
        return estimate_spin(category, {"speed_m_s": fraction * reference.speed_m_s, "angle_deg": 15})
    assert not estimate(0.2) and not estimate(1.7)
    low, medium, high = estimate(1)["spin_rpms"]
    assert low < medium < high
    assert estimate(0.8)["spin_rpms"][1] == pytest.approx(0.8 * medium, abs=50)
    for unsupported in ("PUTTER", "CUSTOM"):
        assert not estimate_spin(unsupported, {"speed_m_s": 43, "angle_deg": 15})


def test_numbered_irons_have_distinct_priors_for_the_same_departure():
    launch = dict(speed_m_s=43, angle_deg=14)
    spins = [estimate_spin("IRON", launch, f"iron-{number}")["spin_rpms"][1] for number in range(3, 10)]
    assert sorted(set(spins)) == spins
    assert estimate_spin("IRON", launch, "custom-club")["representative"] == "Fer 7"


def test_unresolved_size_keeps_angle_without_speed():
    frames = [{"point_px": [200 - i * 18, 100 - i * 4], "accepted": True} for i in range(1, 7)]
    data = {"frames": frames, "measurement_issues": [], "launch": None, "quality": {},
            "observed": {"departure_frame": 1, "start_px": [200, 100], "diameter_px": 6}}
    result = estimate_launch(data)
    assert result["automatic"]["angle_deg"] == pytest.approx(12.53, abs=0.1)
    assert result["automatic"]["target_right"] is False
    assert result["launch"] is None and result["automatic"]["reason_code"] == "scale_unreliable"
