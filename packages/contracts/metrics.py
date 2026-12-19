"""Versioned metric and provenance fields shared by API and exports."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

Origin = Literal["REAL", "SYNTHETIC"]
MetricStatus = Literal["MEASURED", "ESTIMATED", "SIMULATED", "UNAVAILABLE"]


class Metric(BaseModel):
    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    value: int | float | None
    unit: str
    status: MetricStatus
    uncertainty: float | None = None
    method: str
    algorithm_version: str
    assumptions: list[str]
    quality: list[str]
