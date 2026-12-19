"""Integrate first flight, subsequent bounces and a dissipative ground run."""

from collections.abc import Callable
from dataclasses import replace
from math import atan2, ceil, degrees, hypot, inf, isfinite

from .dynamics import (
    Derivative,
    State,
    flight_derivative,
    ground_contact,
    kinetic_energy,
    launch_state,
    rebound,
    rk4,
)
from .model import (
    GRAVITY_M_S2,
    MODEL_VERSION,
    Atmosphere,
    FlightPoint,
    GroundImpact,
    Launch,
    Phase,
    PhysicsOptions,
    SimulationResult,
    SpinScenario,
    Surface,
)

MAX_REBOUNDS = 12
EVENT_TOLERANCE_S = 1e-9


def _record(points: list[FlightPoint], state: State, t: float, phase: Phase) -> None:
    if not points or t > points[-1].t_s:
        points.append(FlightPoint(t, state.x, max(0.0, state.y), state.z, phase, state.speed, state.spin_rpm))


def _crossing(
    before: State,
    dt: float,
    derivative: Derivative,
    event_value: Callable[[State], float],
) -> tuple[float, State]:
    """Find the positive-to-nonpositive zero inside an RK4 step."""
    left = 0.0
    right = dt
    while right - left > EVENT_TOLERANCE_S:
        middle = (left + right) / 2
        if event_value(rk4(before, middle, derivative)) > 0:
            left = middle
        else:
            right = middle
    elapsed = (left + right) / 2
    return elapsed, rk4(before, elapsed, derivative)


def _airborne(
    points: list[FlightPoint],
    start: State,
    clock_s: float,
    phase: Phase,
    derivative: Derivative,
    options: PhysicsOptions,
) -> tuple[State, float, float]:
    apex = start.y
    if start.y == 0 and start.vy <= 0:
        return start, clock_s, apex

    elapsed = 0.0
    state = start
    while elapsed < options.max_flight_time_s:
        dt = min(options.time_step_s, options.max_flight_time_s - elapsed)
        after = rk4(state, dt, derivative)
        if not all(map(isfinite, after)):
            raise ValueError("Le calcul de la trajectoire diverge avec ces paramètres.")
        touchdown = after.y <= 0
        if touchdown:
            dt, after = _crossing(state, dt, derivative, lambda current: current.y)
            after = after._replace(y=0.0)
        if state.vy > 0 >= after.vy:
            apex_time, apex_state = _crossing(state, dt, derivative, lambda current: current.vy)
            apex = max(apex, apex_state.y)
            _record(points, apex_state, clock_s + elapsed + apex_time, phase)

        elapsed += dt
        timestamp = clock_s + elapsed
        apex = max(apex, after.y)
        if touchdown or timestamp >= points[-1].t_s + options.sample_interval_s - EVENT_TOLERANCE_S:
            _record(points, after, timestamp, phase)
        if touchdown:
            return after, timestamp, apex
        state = after

    raise ValueError("La trajectoire n’a pas touché le sol dans le temps de simulation prévu.")


def _roll(
    points: list[FlightPoint],
    start: State,
    clock_s: float,
    launch: Launch,
    surface: Surface,
    options: PhysicsOptions,
) -> tuple[float, float, float, float]:
    horizontal_speed = hypot(start.vx, start.vz)
    if horizontal_speed <= 1e-10:
        return start.x, start.z, 0.0, clock_s

    direction_x = start.vx / horizontal_speed
    direction_z = start.vz / horizontal_speed
    deceleration = surface.rolling_resistance * GRAVITY_M_S2
    stopping_time = horizontal_speed / deceleration
    radius = launch.diameter_m / 2

    # Keep long low-resistance cases bounded without changing their motion or end time.
    intervals = min(2500, ceil(stopping_time / options.sample_interval_s))
    for index in range(1, intervals + 1):
        fraction = index / intervals
        elapsed = stopping_time * fraction
        distance = elapsed * horizontal_speed * (1 - fraction / 2)
        speed = horizontal_speed * (1 - fraction)
        rolling_state = State(
            x=start.x + direction_x * distance,
            z=start.z + direction_z * distance,
            vx=direction_x * speed,
            vz=direction_z * speed,
            wx=direction_z * speed / radius,
            wz=-direction_x * speed / radius,
        )
        _record(points, rolling_state, clock_s + elapsed, "roll")

    distance = horizontal_speed * stopping_time / 2
    return start.x + direction_x * distance, start.z + direction_z * distance, distance, clock_s + stopping_time


def _ground_run(
    points: list[FlightPoint],
    impacts: list[GroundImpact],
    landing: State,
    flight_time: float,
    launch: Launch,
    surface: Surface,
    options: PhysicsOptions,
    derivative: Derivative,
) -> tuple[float, float, float, float, float, bool]:
    contact = landing
    timestamp = flight_time
    capped = False
    for count in range(MAX_REBOUNDS + 1):
        departing = rebound(contact, launch, surface)
        bounce_height = departing.vy**2 / (2 * GRAVITY_M_S2)
        should_roll = bounce_height < surface.min_bounce_height_m
        capped = count == MAX_REBOUNDS and not should_roll
        if should_roll or capped:
            departing = ground_contact(departing, launch.diameter_m / 2, inf)._replace(vy=0.0, wy=0.0)

        impacts.append(
            GroundImpact(
                t_s=timestamp,
                speed_before_m_s=contact.speed,
                speed_after_m_s=departing.speed,
                kinetic_before_j=kinetic_energy(contact, launch),
                kinetic_after_j=kinetic_energy(departing, launch),
            )
        )
        if should_roll or capped:
            break
        contact, timestamp, _ = _airborne(points, departing, timestamp, "bounce", derivative, options)

    bounce_m = hypot(contact.x - landing.x, contact.z - landing.z)
    stop_x, stop_z, roll_m, stop_time = _roll(points, departing, timestamp, launch, surface, options)
    return stop_x, stop_z, roll_m, bounce_m, stop_time, capped


def simulate(
    launch: Launch,
    atmosphere: Atmosphere = Atmosphere(),
    surface: Surface = Surface(),
    options: PhysicsOptions = PhysicsOptions(),
) -> SimulationResult:
    """Simulate under the supplied launch and environmental hypotheses."""
    points: list[FlightPoint] = []
    impacts: list[GroundImpact] = []
    initial = launch_state(launch)
    derivative = flight_derivative(launch, atmosphere, options)
    direct_roll = initial.y == 0 and initial.vy == 0 and options.include_ground_run
    if direct_roll:
        radius = launch.diameter_m / 2
        initial = initial._replace(wx=initial.vz / radius, wy=0.0, wz=-initial.vx / radius)

    _record(points, initial, 0.0, "roll" if direct_roll else "flight")
    landing, flight_time, apex = _airborne(points, initial, 0, "flight", derivative, options)
    stop_x, stop_z, stop_time = landing.x, landing.z, flight_time
    roll_m = bounce_m = 0.0
    capped = False
    if direct_roll:
        stop_x, stop_z, roll_m, stop_time = _roll(points, initial, 0, launch, surface, options)
    elif options.include_ground_run:
        stop_x, stop_z, roll_m, bounce_m, stop_time, capped = _ground_run(
            points, impacts, landing, flight_time, launch, surface, options, derivative
        )

    assumptions = ["Sol plan horizontal", "Densité et vent constants sur la trajectoire"]
    quality_flags = []
    if options.aerodynamics and not direct_roll:
        assumptions.extend(
            (
                f"Traînée à coefficient constant ({options.drag_coefficient:g})",
                f"Scénario de rotation initiale de {launch.spin_rpm:g} tr/min",
            )
        )
        quality_flags.append("aerodynamics_not_calibrated_for_ball")
        if not 25 <= launch.speed_m_s <= 80 and not direct_roll:
            quality_flags.append("launch_speed_outside_reference_range")
    if atmosphere.pressure_pa is None:
        assumptions.append("Pression locale estimée à partir d’une atmosphère standard")
    if options.include_ground_run:
        quality_flags.append("ground_model_not_calibrated_for_surface")
    if direct_roll:
        assumptions.append("Balle déjà en roulement pur au départ")
    if capped:
        quality_flags.append("rebound_limit_reached")

    landing_horizontal_speed = hypot(landing.vx, landing.vz)
    return SimulationResult(
        points=tuple(points),
        carry_m=hypot(landing.x, landing.z),
        total_m=hypot(stop_x, stop_z),
        apex_m=apex,
        flight_time_s=flight_time,
        total_time_s=stop_time,
        landing_angle_deg=degrees(atan2(max(0.0, -landing.vy), landing_horizontal_speed)),
        landing_speed_m_s=landing.speed,
        landing_spin_rpm=landing.spin_rpm,
        roll_m=roll_m,
        bounce_m=bounce_m,
        lateral_m=landing.z,
        landing_x_m=landing.x,
        stop_x_m=stop_x,
        stop_z_m=stop_z,
        air_density_kg_m3=atmosphere.density_kg_m3,
        impacts=tuple(impacts),
        model_version=MODEL_VERSION,
        assumptions=tuple(assumptions),
        quality_flags=tuple(quality_flags),
        launch=launch,
        atmosphere=atmosphere,
        surface=surface,
        options=options,
    )


def spin_scenarios(
    launch: Launch,
    spin_rpms: tuple[float, float, float] = (1500, 3000, 6000),
    *,
    atmosphere: Atmosphere = Atmosphere(),
    surface: Surface = Surface(),
    options: PhysicsOptions = PhysicsOptions(),
) -> tuple[SpinScenario, ...]:
    if len(spin_rpms) != 3 or not 0 <= spin_rpms[0] < spin_rpms[1] < spin_rpms[2]:
        raise ValueError("Les trois hypothèses de rotation doivent être ordonnées et distinctes.")
    return tuple(
        SpinScenario(label, spin, simulate(replace(launch, spin_rpm=spin), atmosphere, surface, options))
        for label, spin in zip(("low", "medium", "high"), spin_rpms, strict=True)
    )
