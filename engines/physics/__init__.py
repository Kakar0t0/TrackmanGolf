"""Independent, deterministic golf ball simulation in SI units."""

from .model import (
    GRAVITY_M_S2,
    MODEL_VERSION,
    SURFACES,
    Atmosphere,
    FlightPoint,
    Launch,
    PhysicsOptions,
    SimulationResult,
    SpinScenario,
    Surface,
)
from .simulation import simulate, spin_scenarios

__all__ = [
    "GRAVITY_M_S2",
    "MODEL_VERSION",
    "SURFACES",
    "Atmosphere",
    "FlightPoint",
    "Launch",
    "PhysicsOptions",
    "SimulationResult",
    "SpinScenario",
    "Surface",
    "simulate",
    "spin_scenarios",
]
