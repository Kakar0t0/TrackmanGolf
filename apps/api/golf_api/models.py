from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from packages.contracts.metrics import Metric, Origin

ShortName = Annotated[str, Field(min_length=1, max_length=80)]
ClubCategory = Literal["DRIVER", "WOOD", "HYBRID", "IRON", "WEDGE", "PUTTER", "CUSTOM"]
TimingMode = Literal["auto", "native", "capture_fps"]
DetectionMode = Literal["background", "interframe", "hybrid"]
ShotStatus = Literal["queued", "running", "completed", "failed", "cancelled"]
ExportFormat = Literal["json", "csv"]


class RequestModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )


class SessionRequest(RequestModel):
    name: ShortName
    origin: Origin = "REAL"


class Session(BaseModel):
    id: str
    name: str
    origin: Origin
    created_at: str
    shot_count: int


class ClubRequest(RequestModel):
    name: ShortName
    category: ClubCategory


class Club(ClubRequest):
    id: str
    created_at: str


class CalibrationRequest(RequestModel):
    name: ShortName
    origin: Origin = "REAL"
    cols: int = Field(ge=5, le=20)
    rows: int = Field(ge=4, le=20)
    square_mm: float = Field(ge=8, le=120)
    tee_x: float = Field(ge=0, le=16384)
    tee_y: float = Field(ge=0, le=16384)
    target_right: bool = True
    ball_diameter_mm: float = Field(42.67, ge=35, le=55)
    camera_notes: str = Field("", max_length=600)
    tee_height_mm: float = Field(0, ge=0, le=120)


PixelCoordinate = Annotated[float, Field(ge=0, le=4096)]
PixelPoint = tuple[PixelCoordinate, PixelCoordinate]


class PlaneCalibrationRequest(RequestModel):
    name: ShortName
    frame_index: int = Field(ge=0, lt=5000)
    reference_px: tuple[PixelPoint, PixelPoint, PixelPoint, PixelPoint]
    tee_px: PixelPoint
    width_mm: float = Field(ge=50, le=6000)
    height_mm: float = Field(ge=50, le=6000)
    target_right: bool
    attests_plane: Literal[True]
    ball_diameter_mm: float = Field(42.67, ge=35, le=55)
    tee_height_mm: float = Field(0, ge=0, le=120)


class TimingSelection(RequestModel):
    timing_mode: TimingMode = "auto"
    timing_attested: bool = False
    capture_fps: float | None = Field(None, ge=29, le=1000)

    @model_validator(mode="after")
    def check_time_source(self):
        if self.timing_mode == "native" and not self.timing_attested:
            raise ValueError("Confirmez que les horodatages suivent le temps réel de capture.")
        if self.timing_mode != "capture_fps" and self.capture_fps is not None:
            raise ValueError("Réservez la cadence saisie au mode cadence connue.")
        if self.timing_mode == "capture_fps":
            if self.capture_fps is None:
                raise ValueError("Indiquez la cadence réelle d’acquisition, en images par seconde.")
            if not self.timing_attested:
                raise ValueError("Confirmez que l’export uniforme conserve chaque image d’origine exactement une fois.")
        return self


class CaptureRequest(TimingSelection):
    session_id: UUID | None = None
    club_id: str = Field(min_length=1, max_length=80)
    calibration_id: UUID | None = None
    detection_mode: DetectionMode = "hybrid"


class MeasurementRequest(TimingSelection):
    revision: int = Field(ge=0)
    calibration_id: UUID | None = None


class ShotFilters(RequestModel):
    session_id: UUID | None = None
    club_id: str | None = Field(None, min_length=1, max_length=80)
    origin: Origin | None = None
    from_date: date | None = None
    to_date: date | None = None
    from_at: AwareDatetime | None = None
    before_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_dates(self):
        if self.from_date and self.to_date and self.from_date > self.to_date:
            raise ValueError("La date de début doit précéder la date de fin.")
        if self.from_at and self.before_at and self.from_at >= self.before_at:
            raise ValueError("Le début de la période doit précéder sa fin.")
        return self


class ShotSummary(BaseModel):
    id: str
    session_id: str
    club_id: str
    calibration_id: str | None
    origin: Origin
    filename: str
    created_at: str
    status: ShotStatus
    progress: float
    error: str | None
    revision: int
    metrics: dict[str, Metric]


class CorrectionRequest(RequestModel):
    revision: int = Field(ge=0)
    frame_index: int = Field(ge=0, le=24000)
    x_px: float | None = Field(None, ge=0, le=16384)
    y_px: float | None = Field(None, ge=0, le=16384)
    reason: str = Field(min_length=1, max_length=400)

    @model_validator(mode="after")
    def check_coordinates(self):
        if (self.x_px is None) != (self.y_px is None):
            raise ValueError("Renseignez les deux coordonnées ou excluez l’image.")
        return self


Spin = Annotated[float, Field(ge=0, le=14000)]


class SimulationSettings(RequestModel):
    drag_coefficient: float = Field(0.25, ge=0.1, le=0.6)
    lift_scale: float = Field(1.5, ge=0, le=3)
    spin_source: Literal["manual", "club"] = "manual"
    temperature_c: float = Field(15, ge=-40, le=60)
    altitude_m: float = Field(0, ge=-500, le=6000)
    pressure_pa: float | None = Field(None, ge=40000, le=115000)
    relative_humidity: float = Field(0, ge=0, le=1)
    wind_x_m_s: float = Field(0, ge=-40, le=40)
    wind_y_m_s: float = Field(0, ge=-20, le=20)
    wind_z_m_s: float = Field(0, ge=-40, le=40)
    surface: Literal["fairway", "green", "soft"] = "fairway"
    spin_rpms: tuple[Spin, Spin, Spin] = (1500, 3500, 6500)

    @model_validator(mode="after")
    def check_spin_order(self):
        low, medium, high = self.spin_rpms
        if not low <= medium <= high:
            raise ValueError("Saisissez les trois hypothèses de rotation en ordre croissant.")
        return self


class SimulationRequest(SimulationSettings):
    revision: int = Field(ge=0)
