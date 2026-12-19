"""Inputs and outputs for the SI ball-flight model."""

from dataclasses import dataclass
from math import exp, isfinite
from typing import Literal

MODEL_VERSION = "golf-flight-0.1.0"
GRAVITY_M_S2 = 9.80665
DRY_AIR_R = 287.05
WATER_VAPOUR_R = 461.5

Phase = Literal["flight", "bounce", "roll"]


def _check_range(name: str, value: float, lower: float, upper: float) -> None:
    if not isfinite(value) or not lower <= value <= upper:
        raise ValueError(f"{name} doit être compris entre {lower:g} et {upper:g}.")


@dataclass(frozen=True, slots=True)
class Launch:
    """x points downrange, y up, z to the golfer's right."""

    speed_m_s: float
    elevation_deg: float
    azimuth_deg: float = 0.0
    height_m: float = 0.0
    spin_rpm: float = 0.0
    spin_axis_tilt_deg: float = 0.0
    diameter_m: float = 0.04267
    mass_kg: float = 0.04593

    def __post_init__(self) -> None:
        _check_range("Vitesse initiale (m/s)", self.speed_m_s, 0, 130)
        _check_range("Élévation (°)", self.elevation_deg, -90, 90)
        _check_range("Azimut (°)", self.azimuth_deg, -180, 180)
        _check_range("Hauteur de départ (m)", self.height_m, 0, 10)
        _check_range("Rotation hypothétique (tr/min)", self.spin_rpm, 0, 15000)
        _check_range("Inclinaison de l’axe (°)", self.spin_axis_tilt_deg, -180, 180)
        _check_range("Diamètre (m)", self.diameter_m, 0.03, 0.07)
        _check_range("Masse (kg)", self.mass_kg, 0.02, 0.10)


@dataclass(frozen=True, slots=True)
class Atmosphere:
    temperature_c: float = 15.0
    altitude_m: float = 0.0
    pressure_pa: float | None = None
    relative_humidity: float = 0.0
    wind_x_m_s: float = 0.0
    wind_y_m_s: float = 0.0
    wind_z_m_s: float = 0.0

    def __post_init__(self) -> None:
        _check_range("Température (°C)", self.temperature_c, -40, 60)
        _check_range("Altitude (m)", self.altitude_m, -500, 6000)
        _check_range("Humidité relative (fraction)", self.relative_humidity, 0, 1)
        for component in (self.wind_x_m_s, self.wind_y_m_s, self.wind_z_m_s):
            _check_range("Composante du vent (m/s)", component, -40, 40)
        if self.pressure_pa is not None:
            _check_range("Pression absolue locale (Pa)", self.pressure_pa, 40000, 115000)

    @property
    def station_pressure_pa(self) -> float:
        if self.pressure_pa is not None:
            return self.pressure_pa
        sea_level_temperature_k = 288.15
        lapse_rate = 0.0065
        temperature_ratio = 1 - lapse_rate * self.altitude_m / sea_level_temperature_k
        return 101325 * temperature_ratio ** (GRAVITY_M_S2 / (DRY_AIR_R * lapse_rate))

    @property
    def density_kg_m3(self) -> float:
        t = self.temperature_c
        temperature_k = t + 273.15
        saturation_vapour_pa = 611.21 * exp((18.678 - t / 234.5) * t / (257.14 + t))
        water_vapour_pa = self.relative_humidity * saturation_vapour_pa
        dry_air_pa = self.station_pressure_pa - water_vapour_pa
        return (dry_air_pa / DRY_AIR_R + water_vapour_pa / WATER_VAPOUR_R) / temperature_k


@dataclass(frozen=True, slots=True)
class Surface:
    name: str = "fairway"
    restitution: float | None = None
    sliding_friction: float = 0.40
    rolling_resistance: float = 1.00
    min_bounce_height_m: float = 0.005

    def __post_init__(self) -> None:
        if self.restitution is not None:
            _check_range("Restitution normale", self.restitution, 0, 0.95)
        _check_range("Frottement de glissement", self.sliding_friction, 0, 1.5)
        _check_range("Résistance au roulement", self.rolling_resistance, 0.01, 3)
        _check_range("Hauteur minimale du rebond (m)", self.min_bounce_height_m, 0.001, 0.1)

    def normal_restitution(self, normal_speed_m_s: float) -> float:
        if self.restitution is not None:
            return self.restitution
        v = abs(normal_speed_m_s)
        if v > 20:
            return 0.120
        return 0.510 - 0.0375 * v + 0.000903 * v * v


SURFACES = {
    "fairway": Surface(),
    "green": Surface(name="green", rolling_resistance=(5 / 7) * 0.131),
    "soft": Surface(name="soft", restitution=0.12, rolling_resistance=1.25),
}


@dataclass(frozen=True, slots=True)
class PhysicsOptions:
    aerodynamics: bool = True
    include_ground_run: bool = True
    drag_coefficient: float = 0.25
    lift_scale: float = 1.50
    max_lift_coefficient: float = 0.35
    spin_decay_coefficient: float = 2e-5
    time_step_s: float = 0.01
    sample_interval_s: float = 0.02
    max_flight_time_s: float = 30.0

    def __post_init__(self) -> None:
        _check_range("Coefficient de traînée", self.drag_coefficient, 0, 2)
        _check_range("Pente de portance", self.lift_scale, 0, 5)
        _check_range("Borne du coefficient de portance", self.max_lift_coefficient, 0, 1)
        _check_range("Coefficient de décroissance du spin", self.spin_decay_coefficient, 0, 0.001)
        _check_range("Pas d’intégration (s)", self.time_step_s, 0.001, 0.1)
        _check_range("Pas de restitution (s)", self.sample_interval_s, 0.01, 0.2)
        _check_range("Temps de vol maximal (s)", self.max_flight_time_s, 1, 60)


@dataclass(frozen=True, slots=True)
class FlightPoint:
    t_s: float
    x_m: float
    y_m: float
    z_m: float
    phase: Phase
    speed_m_s: float
    spin_rpm: float


@dataclass(frozen=True, slots=True)
class GroundImpact:
    t_s: float
    speed_before_m_s: float
    speed_after_m_s: float
    kinetic_before_j: float
    kinetic_after_j: float


@dataclass(frozen=True, slots=True)
class SimulationResult:
    points: tuple[FlightPoint, ...]
    carry_m: float
    total_m: float
    apex_m: float
    flight_time_s: float
    total_time_s: float
    landing_angle_deg: float
    landing_speed_m_s: float
    landing_spin_rpm: float
    roll_m: float
    bounce_m: float
    lateral_m: float
    landing_x_m: float
    stop_x_m: float
    stop_z_m: float
    air_density_kg_m3: float
    impacts: tuple[GroundImpact, ...]
    model_version: str
    assumptions: tuple[str, ...]
    quality_flags: tuple[str, ...]
    launch: Launch
    atmosphere: Atmosphere
    surface: Surface
    options: PhysicsOptions


@dataclass(frozen=True, slots=True)
class SpinScenario:
    label: str
    spin_rpm: float
    result: SimulationResult
