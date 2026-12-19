import json
from dataclasses import asdict, replace
from math import cos, pi, radians, sin, sqrt

import pytest

from engines.physics import (
    GRAVITY_M_S2,
    MODEL_VERSION,
    SURFACES,
    Atmosphere,
    Launch,
    PhysicsOptions,
    Surface,
    simulate,
    spin_scenarios,
)
from engines.physics.dynamics import flight_derivative, launch_state

pytestmark = pytest.mark.scientific

VACUUM_FLIGHT = PhysicsOptions(aerodynamics=False, include_ground_run=False)
AIRBORNE_ONLY = PhysicsOptions(include_ground_run=False)


def test_vacuum_trajectory_matches_analytic_flight_in_three_dimensions():
    launch = Launch(36, 31, azimuth_deg=-24, height_m=1.13)
    result = simulate(launch, options=VACUUM_FLIGHT)
    elevation = radians(launch.elevation_deg)
    azimuth = radians(launch.azimuth_deg)
    horizontal_speed = launch.speed_m_s * cos(elevation)
    vertical_speed = launch.speed_m_s * sin(elevation)
    gravity = GRAVITY_M_S2
    time = (vertical_speed + sqrt(vertical_speed**2 + 2 * gravity * launch.height_m)) / gravity
    apex = launch.height_m + vertical_speed**2 / (2 * gravity)

    assert result.flight_time_s == pytest.approx(time, abs=1e-8)
    assert result.apex_m == pytest.approx(apex, abs=1e-8)
    assert result.carry_m == pytest.approx(time * horizontal_speed, abs=1e-6)
    assert result.total_m == result.carry_m
    assert result.points[-1].y_m == 0
    for point in result.points:
        assert point.x_m == pytest.approx(point.t_s * horizontal_speed * cos(azimuth), abs=1e-6)
        assert point.z_m == pytest.approx(point.t_s * horizontal_speed * sin(azimuth), abs=1e-6)
        expected_height = launch.height_m + point.t_s * vertical_speed - 0.5 * gravity * point.t_s**2
        assert point.y_m == pytest.approx(expected_height, abs=1e-6)


def test_vacuum_conserves_mechanical_energy_and_spin_until_impact():
    launch = Launch(55, 22, height_m=0.04, spin_rpm=3000)
    result = simulate(launch, options=VACUUM_FLIGHT)
    initial = 0.5 * launch.speed_m_s**2 + GRAVITY_M_S2 * launch.height_m
    for point in result.points:
        assert 0.5 * point.speed_m_s**2 + GRAVITY_M_S2 * point.y_m == pytest.approx(initial, abs=1e-6)
        assert point.spin_rpm == pytest.approx(launch.spin_rpm)


def test_drag_and_spin_decay_dissipate_energy_in_still_air():
    launch = Launch(58, 15, spin_rpm=3250)
    result = simulate(launch, options=AIRBORNE_ONLY)
    energy = [0.5 * point.speed_m_s**2 + GRAVITY_M_S2 * point.y_m for point in result.points]
    assert all(after < before for before, after in zip(energy, energy[1:]))
    assert result.landing_speed_m_s < launch.speed_m_s
    assert 0 < result.landing_spin_rpm < launch.spin_rpm


def test_force_components_follow_the_si_drag_and_magnus_equations():
    launch = Launch(55, 0, spin_rpm=2500)
    air = Atmosphere(wind_x_m_s=5)
    options = PhysicsOptions()
    initial = launch_state(launch)
    acceleration = flight_derivative(launch, air, options)(initial)
    radius = launch.diameter_m / 2
    u = launch.speed_m_s - air.wind_x_m_s
    spin_rad_s = launch.spin_rpm * 2 * pi / 60
    force_per_mass = air.density_kg_m3 * pi * radius**2 * u**2 / (2 * launch.mass_kg)
    lift_coefficient = options.lift_scale * radius * spin_rad_s / u
    assert acceleration.vx == pytest.approx(-force_per_mass * options.drag_coefficient)
    assert acceleration.vy == pytest.approx(force_per_mass * lift_coefficient - GRAVITY_M_S2)
    assert acceleration.vz == 0
    assert acceleration.wz == pytest.approx(-options.spin_decay_coefficient * u * spin_rad_s / radius)


def test_backspin_adds_lift_and_spin_scenarios_keep_input_unchanged():
    launch = Launch(65, 13)
    results = spin_scenarios(launch, (0, 2500, 6000), options=AIRBORNE_ONLY)
    assert [item.label for item in results] == ["low", "medium", "high"]
    assert [item.result.launch.spin_rpm for item in results] == [0, 2500, 6000]
    assert results[0].result.apex_m < results[1].result.apex_m < results[2].result.apex_m
    assert results[0].result.carry_m < results[1].result.carry_m
    assert launch.spin_rpm == 0


def test_headwind_and_tailwind_change_carry_under_the_drag_only_model():
    launch = Launch(50, 23)
    headwind = simulate(launch, Atmosphere(wind_x_m_s=-6), options=AIRBORNE_ONLY)
    calm = simulate(launch, options=AIRBORNE_ONLY)
    tailwind = simulate(launch, Atmosphere(wind_x_m_s=6), options=AIRBORNE_ONLY)
    vacuum = simulate(launch, options=VACUUM_FLIGHT)
    assert headwind.carry_m < calm.carry_m < tailwind.carry_m < vacuum.carry_m
    assert calm.lateral_m == 0


def test_mirrored_launch_and_crosswind_yield_mirrored_trajectories():
    launch = Launch(60, 16, azimuth_deg=4, spin_axis_tilt_deg=12, spin_rpm=3450)
    right = simulate(launch, Atmosphere(wind_z_m_s=5))
    left = simulate(replace(launch, azimuth_deg=-4, spin_axis_tilt_deg=-12), Atmosphere(wind_z_m_s=-5))
    assert right.lateral_m > 0
    assert right.lateral_m == pytest.approx(-left.lateral_m, abs=1e-7)
    assert right.stop_z_m == pytest.approx(-left.stop_z_m, abs=1e-7)
    assert right.carry_m == pytest.approx(left.carry_m, abs=1e-7)
    assert right.total_m == pytest.approx(left.total_m, abs=1e-7)


def test_rebound_of_vertical_drop_has_expected_restitution_and_height():
    launch = Launch(0, 0, height_m=1.2)
    result = simulate(launch, surface=Surface(restitution=0.5), options=PhysicsOptions(aerodynamics=False))
    first_impact = result.impacts[0]
    assert first_impact.speed_before_m_s == pytest.approx(sqrt(2 * GRAVITY_M_S2 * launch.height_m), abs=1e-7)
    assert first_impact.speed_after_m_s == pytest.approx(first_impact.speed_before_m_s * 0.5)
    assert first_impact.kinetic_after_j == pytest.approx(first_impact.kinetic_before_j * 0.25)
    assert max(point.y_m for point in result.points if point.phase == "bounce") == pytest.approx(0.3, abs=1e-7)
    assert result.total_m == 0


@pytest.mark.parametrize("spin_rpm", [0, 3000, 10000])
def test_contacts_are_dissipative_and_output_never_crosses_the_surface(spin_rpm):
    result = simulate(Launch(65, 21, height_m=0.02, spin_rpm=spin_rpm, spin_axis_tilt_deg=20))
    assert result.impacts
    for impact in result.impacts:
        assert 0 <= impact.kinetic_after_j <= impact.kinetic_before_j + 1e-12
        contact = next(point for point in result.points if point.t_s == impact.t_s)
        assert contact.y_m == 0

    assert all(point.y_m >= 0 for point in result.points)
    assert all(right.t_s > left.t_s for left, right in zip(result.points, result.points[1:]))
    assert result.points[-1].t_s == result.total_time_s
    assert result.points[-1].speed_m_s == pytest.approx(0, abs=1e-10)


def test_putt_uses_analytic_constant_deceleration_and_surface_preference():
    launch = Launch(4, 0, azimuth_deg=15)
    green = SURFACES["green"]
    deceleration = green.rolling_resistance * GRAVITY_M_S2
    result = simulate(launch, surface=green)

    assert result.flight_time_s == result.carry_m == result.bounce_m == 0
    assert result.roll_m == pytest.approx(launch.speed_m_s**2 / (2 * deceleration))
    assert result.total_time_s == pytest.approx(launch.speed_m_s / deceleration)
    assert result.stop_z_m == pytest.approx(result.roll_m * sin(radians(launch.azimuth_deg)))
    assert result.roll_m > simulate(launch, surface=SURFACES["fairway"]).roll_m
    assert all(point.phase == "roll" and point.y_m == 0 for point in result.points)
    assert all(after.speed_m_s < before.speed_m_s for before, after in zip(result.points, result.points[1:]))


def test_time_step_refinement_converges_for_carry_and_apex():
    launch = Launch(68, 12, spin_rpm=2300)
    atmosphere = Atmosphere(wind_z_m_s=4)
    options = replace(AIRBORNE_ONLY, max_lift_coefficient=0.6)
    reference = simulate(launch, atmosphere, options=replace(options, time_step_s=0.001))
    coarse = simulate(launch, atmosphere, options=replace(options, time_step_s=0.10))
    refined = simulate(launch, atmosphere, options=replace(options, time_step_s=0.025))
    assert abs(refined.carry_m - reference.carry_m) < abs(coarse.carry_m - reference.carry_m)
    assert abs(refined.apex_m - reference.apex_m) < abs(coarse.apex_m - reference.apex_m)
    assert refined.carry_m == pytest.approx(reference.carry_m, abs=0.001)
    assert refined.apex_m == pytest.approx(reference.apex_m, abs=0.001)


def test_density_responds_to_heat_altitude_humidity_and_local_pressure():
    baseline = Atmosphere()
    assert baseline.density_kg_m3 == pytest.approx(1.225, abs=0.002)
    assert Atmosphere(altitude_m=1700).density_kg_m3 < baseline.density_kg_m3
    assert Atmosphere(temperature_c=35).density_kg_m3 < baseline.density_kg_m3
    assert Atmosphere(relative_humidity=1).density_kg_m3 < baseline.density_kg_m3
    assert Atmosphere(altitude_m=1700, pressure_pa=101325).density_kg_m3 == baseline.density_kg_m3


def test_stationary_ball_has_no_motion_and_result_is_json_serializable():
    result = simulate(Launch(0, 0))
    assert result.carry_m == result.total_m == result.total_time_s == 0
    assert len(result.points) == 1
    payload = json.loads(json.dumps(asdict(result), allow_nan=False))
    assert payload["model_version"] == MODEL_VERSION
    assert payload["launch"]["diameter_m"] == 0.04267


def test_invalid_inputs_and_unbounded_flight_fail_explicitly():
    with pytest.raises(ValueError, match="Vitesse initiale"):
        Launch(float("nan"), 13)
    with pytest.raises(ValueError, match="Pression"):
        Atmosphere(pressure_pa=1013)
    with pytest.raises(ValueError, match="Restitution"):
        Surface(restitution=1.01)
    with pytest.raises(ValueError, match="ordonnées"):
        spin_scenarios(Launch(65, 13), (3000, 3000, 6000))
    with pytest.raises(ValueError, match="temps de simulation"):
        simulate(Launch(50, 60), options=replace(VACUUM_FLIGHT, max_flight_time_s=1))
