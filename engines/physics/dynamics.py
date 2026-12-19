"""Aerodynamic forces, fixed-step RK4, and dissipative turf contact."""

from collections.abc import Callable
from math import cos, hypot, pi, radians, sin
from typing import NamedTuple

from .model import GRAVITY_M_S2, Atmosphere, Launch, PhysicsOptions, Surface

SPHERE_INERTIA_FACTOR = 0.40


class State(NamedTuple):
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    vx: float = 0.0
    vy: float = 0.0
    vz: float = 0.0
    wx: float = 0.0
    wy: float = 0.0
    wz: float = 0.0

    @property
    def speed(self) -> float:
        return hypot(self.vx, self.vy, self.vz)

    @property
    def spin_rpm(self) -> float:
        return hypot(self.wx, self.wy, self.wz) * 60 / (2 * pi)


Derivative = Callable[[State], State]


def launch_state(launch: Launch) -> State:
    azimuth = radians(launch.azimuth_deg)
    elevation = radians(launch.elevation_deg)
    tilt = radians(launch.spin_axis_tilt_deg)
    ground_speed = launch.speed_m_s * cos(elevation)
    spin_rad_s = launch.spin_rpm * 2 * pi / 60
    return State(
        y=launch.height_m,
        vx=ground_speed * cos(azimuth),
        vy=launch.speed_m_s * sin(elevation),
        vz=ground_speed * sin(azimuth),
        wx=-spin_rad_s * cos(tilt) * sin(azimuth),
        wy=-spin_rad_s * sin(tilt),
        wz=spin_rad_s * cos(tilt) * cos(azimuth),
    )


def ballistic_derivative(state: State) -> State:
    return State(state.vx, state.vy, state.vz, 0, -GRAVITY_M_S2)


def flight_derivative(launch: Launch, atmosphere: Atmosphere, options: PhysicsOptions) -> Derivative:
    if not options.aerodynamics:
        return ballistic_derivative

    radius = launch.diameter_m / 2
    aero_force_factor = atmosphere.density_kg_m3 * pi * radius**2 / (2 * launch.mass_kg)

    def derivative(state: State) -> State:
        ux = state.vx - atmosphere.wind_x_m_s
        uy = state.vy - atmosphere.wind_y_m_s
        uz = state.vz - atmosphere.wind_z_m_s
        air_speed = hypot(ux, uy, uz)
        if air_speed <= 1e-12:
            return ballistic_derivative(state)

        drag_factor = -aero_force_factor * options.drag_coefficient * air_speed
        # omega × air velocity: positive z spin and positive x velocity lift up.
        cross_x = state.wy * uz - state.wz * uy
        cross_y = state.wz * ux - state.wx * uz
        cross_z = state.wx * uy - state.wy * ux
        cross_magnitude = hypot(cross_x, cross_y, cross_z)
        lift_factor = aero_force_factor * options.lift_scale * radius
        if cross_magnitude > 0:
            lift_limit = aero_force_factor * options.max_lift_coefficient * air_speed**2
            lift_factor = min(lift_factor, lift_limit / cross_magnitude)

        spin_rate_factor = -options.spin_decay_coefficient * air_speed / radius
        return State(
            state.vx,
            state.vy,
            state.vz,
            drag_factor * ux + lift_factor * cross_x,
            drag_factor * uy + lift_factor * cross_y - GRAVITY_M_S2,
            drag_factor * uz + lift_factor * cross_z,
            spin_rate_factor * state.wx,
            spin_rate_factor * state.wy,
            spin_rate_factor * state.wz,
        )

    return derivative


def _shift(state: State, increment: State, scale: float) -> State:
    return State(*(base + scale * delta for base, delta in zip(state, increment)))


def rk4(state: State, dt: float, derivative: Derivative) -> State:
    k1 = derivative(state)
    k2 = derivative(_shift(state, k1, dt / 2))
    k3 = derivative(_shift(state, k2, dt / 2))
    k4 = derivative(_shift(state, k3, dt))
    return State(
        *(
            base + dt / 6 * (a + 2 * b + 2 * c + d)
            for base, a, b, c, d in zip(state, k1, k2, k3, k4)
        )
    )


def kinetic_energy(state: State, launch: Launch) -> float:
    radius = launch.diameter_m / 2
    inertia = SPHERE_INERTIA_FACTOR * launch.mass_kg * radius**2
    return 0.5 * (launch.mass_kg * state.speed**2 + inertia * hypot(state.wx, state.wy, state.wz)**2)


def ground_contact(state: State, radius: float, max_tangent_velocity_delta: float) -> State:
    """Apply tangential impulse per unit mass, bounded by the Coulomb limit."""
    slip_x = state.vx + radius * state.wz
    slip_z = state.vz - radius * state.wx
    speed_of_contact = hypot(slip_x, slip_z)
    if speed_of_contact == 0:
        return state

    sticking_factor = SPHERE_INERTIA_FACTOR / (1 + SPHERE_INERTIA_FACTOR)
    impulse_factor = min(sticking_factor, max_tangent_velocity_delta / speed_of_contact)
    impulse_x = -impulse_factor * slip_x
    impulse_z = -impulse_factor * slip_z
    rotation_factor = 1 / (SPHERE_INERTIA_FACTOR * radius)
    return state._replace(
        vx=state.vx + impulse_x,
        vz=state.vz + impulse_z,
        wx=state.wx - impulse_z * rotation_factor,
        wz=state.wz + impulse_x * rotation_factor,
    )


def rebound(state: State, launch: Launch, surface: Surface) -> State:
    restitution = surface.normal_restitution(state.vy)
    normal_speed = abs(state.vy)
    friction_limit = surface.sliding_friction * (1 + restitution) * normal_speed
    tangential = ground_contact(state, launch.diameter_m / 2, friction_limit)
    return tangential._replace(vy=restitution * normal_speed)
