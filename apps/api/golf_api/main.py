import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import ValidationError
from starlette.datastructures import Headers
from starlette.middleware.trustedhost import TrustedHostMiddleware

from engines.vision import VisionError
from engines.vision.media import MAX_FILE_BYTES, MAX_FRAMES, binary, extract_frame
from packages.contracts.metrics import Origin

from .exports import diagnostic_response, history_response
from .models import (
    CalibrationRequest,
    CaptureRequest,
    Club,
    ClubRequest,
    CorrectionRequest,
    DetectionMode,
    ExportFormat,
    MeasurementRequest,
    PlaneCalibrationRequest,
    Session,
    SessionRequest,
    ShotFilters,
    ShotSummary,
    SimulationRequest,
    TimingMode,
)
from .service import AnalysisJobs, calibration_payload, correct, create_calibration, create_reference_calibration, measure_shot, resimulate
from .store import Store, StoreError

APP_VERSION = "0.3.0"
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[3] / "data"
REQUEST_LIMIT = MAX_FILE_BYTES + 1024**2


class HistoryQuery(ShotFilters):
    limit: int = Query(200, ge=1, le=500)
    offset: int = Query(0, ge=0)


class ExportQuery(ShotFilters):
    format: ExportFormat = "json"


def _local_origin(origin: str) -> bool:
    try:
        parsed = urlsplit(origin)
        return parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"}
    except ValueError:
        return False


class LocalImportGuard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        origin = headers.get("origin")
        if origin is not None and not _local_origin(origin):
            await JSONResponse({"detail": "Cette application est accessible en local."}, 403)(scope, receive, send)
            return
        length = headers.get("content-length")
        if length and (not length.isdecimal() or len(length) > 10 or int(length) > REQUEST_LIMIT):
            await JSONResponse({"detail": "Le fichier transmis est trop volumineux."}, 413)(scope, receive, send)
            return

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > REQUEST_LIMIT:
                raise HTTPException(413, "Le fichier transmis est trop volumineux.")
            return message

        await self.app(scope, limited_receive, send)


def _validation_response(exc: ValidationError | RequestValidationError) -> JSONResponse:
    errors = []
    for issue in exc.errors():
        location = ".".join(str(item) for item in issue["loc"] if item not in ("body", "query", "path"))
        detail = issue["msg"]
        if issue["type"] == "value_error":
            message = detail.removeprefix("Value error, ")
        elif issue["type"] == "missing":
            message = "Champ obligatoire."
        else:
            message = "Valeur ou format incorrect."
        errors.append({"field": location, "message": message})
    first = errors[0] if errors else {"field": "", "message": "Vérifiez les données saisies."}
    field = first["field"]
    message = first["message"]
    return JSONResponse({"detail": f"{field} — {message}" if field else message, "errors": errors}, 422)


def create_app(data_dir: Path | None = None) -> FastAPI:
    store = Store(data_dir or Path(os.environ.get("GOLF_DATA_DIR", DEFAULT_DATA_DIR)))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.initialize()
        app.state.jobs = AnalysisJobs(store)
        try:
            yield
        finally:
            app.state.jobs.shutdown()

    app = FastAPI(title="Golf Launch Monitor", version=APP_VERSION, lifespan=lifespan)
    app.add_middleware(LocalImportGuard)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    @app.exception_handler(StoreError)
    async def store_error(_request, exc):
        return JSONResponse({"detail": str(exc)}, exc.status)

    @app.exception_handler(VisionError)
    async def vision_error(_request, exc):
        return JSONResponse({"detail": str(exc)}, 422)

    @app.exception_handler(RequestValidationError)
    @app.exception_handler(ValidationError)
    async def validation_error(_request, exc):
        return _validation_response(exc)

    @app.get("/api/health")
    def health():
        media = {}
        for name in ("ffmpeg", "ffprobe"):
            try:
                binary(name)
                media[name] = True
            except VisionError:
                media[name] = False
        return {"status": "ok", "version": APP_VERSION, "media": media}

    @app.get("/api/sessions", response_model=list[Session])
    def sessions():
        return store.sessions()

    @app.post("/api/sessions", response_model=Session, status_code=201)
    def add_session(fields: SessionRequest):
        return store.add_session(fields.name, fields.origin)

    @app.get("/api/clubs", response_model=list[Club])
    def clubs():
        return store.clubs()

    @app.post("/api/clubs", response_model=Club, status_code=201)
    def add_club(fields: ClubRequest):
        return store.add_club(fields.name, fields.category)

    @app.get("/api/calibrations")
    def calibrations():
        return [calibration_payload(item) for item in store.calibrations()]

    @app.post("/api/calibrations", status_code=201)
    def add_calibration(
        name: Annotated[str, Form()],
        cols: Annotated[int, Form()],
        rows: Annotated[int, Form()],
        square_mm: Annotated[float, Form()],
        tee_x: Annotated[float, Form()],
        tee_y: Annotated[float, Form()],
        intrinsic_images: Annotated[list[UploadFile], File()],
        pose_image: Annotated[UploadFile, File()],
        origin: Annotated[Origin, Form()] = "REAL",
        target_right: Annotated[bool, Form()] = True,
        ball_diameter_mm: Annotated[float, Form()] = 42.67,
        camera_notes: Annotated[str, Form()] = "",
        tee_height_mm: Annotated[float, Form()] = 0.0,
    ):
        fields = CalibrationRequest(
            name=name, origin=origin, cols=cols, rows=rows, square_mm=square_mm, tee_x=tee_x, tee_y=tee_y,
            target_right=target_right, ball_diameter_mm=ball_diameter_mm, camera_notes=camera_notes,
            tee_height_mm=tee_height_mm,
        )
        return create_calibration(store, fields, intrinsic_images, pose_image)

    @app.get("/api/calibrations/{calibration_id}/pose", response_class=FileResponse)
    def pose_image(calibration_id: UUID):
        calibration = store.calibration(str(calibration_id))
        pose = store.root / "calibrations" / str(calibration_id) / calibration["pose_name"]
        if not pose.is_file():
            raise StoreError(404, "La photo de pose est absente du stockage local.")
        return FileResponse(pose)

    @app.get("/api/shots", response_model=list[ShotSummary])
    def list_shots(fields: Annotated[HistoryQuery, Query()]):
        return store.shots(fields, fields.limit, fields.offset)

    @app.post("/api/shots", response_model=ShotSummary, status_code=202)
    def add_shot(
        file: Annotated[UploadFile, File()],
        club_id: Annotated[str, Form()],
        session_id: Annotated[UUID | None, Form()] = None,
        calibration_id: Annotated[UUID | None, Form()] = None,
        timing_mode: Annotated[TimingMode, Form()] = "auto",
        timing_attested: Annotated[bool, Form()] = False,
        capture_fps: Annotated[float | None, Form()] = None,
        detection_mode: Annotated[DetectionMode, Form()] = "hybrid",
    ):
        fields = CaptureRequest(
            session_id=session_id, club_id=club_id, calibration_id=calibration_id,
            timing_mode=timing_mode, timing_attested=timing_attested, capture_fps=capture_fps,
            detection_mode=detection_mode,
        )
        return app.state.jobs.submit_capture(fields, file)

    @app.post("/api/demo", response_model=ShotSummary, status_code=202)
    def demo():
        return app.state.jobs.submit_demo()

    @app.get("/api/shots/{shot_id}")
    def shot(shot_id: UUID):
        return store.shot(str(shot_id))

    @app.post("/api/shots/{shot_id}/calibrations/plane", status_code=201)
    def add_plane_calibration(shot_id: UUID, fields: PlaneCalibrationRequest):
        return create_reference_calibration(store, str(shot_id), fields)

    @app.post("/api/shots/{shot_id}/measure")
    def measure(shot_id: UUID, fields: MeasurementRequest):
        return measure_shot(store, str(shot_id), fields)

    @app.post("/api/shots/{shot_id}/cancel", response_model=ShotSummary)
    def cancel(shot_id: UUID):
        return app.state.jobs.cancel(str(shot_id))

    @app.get("/api/shots/{shot_id}/frames/{index}")
    def frame(shot_id: UUID, index: int):
        source = store.media_path(str(shot_id))
        if not source.is_file() or not 0 <= index < MAX_FRAMES:
            raise StoreError(404, "Cette image est absente du stockage local.")
        return Response(extract_frame(source, index), media_type="image/png")

    @app.get("/api/shots/{shot_id}/media", response_class=FileResponse)
    def shot_media(shot_id: UUID):
        source = store.media_path(str(shot_id))
        if not source.is_file():
            raise StoreError(404, "La vidéo originale est absente du stockage local.")
        media_type = "video/quicktime" if source.suffix.lower() == ".mov" else "video/mp4"
        return FileResponse(source, media_type=media_type)

    @app.post("/api/shots/{shot_id}/corrections")
    def correct_shot(shot_id: UUID, fields: CorrectionRequest):
        return correct(store, str(shot_id), fields)

    @app.post("/api/shots/{shot_id}/simulate")
    def simulate_shot(shot_id: UUID, fields: SimulationRequest):
        return resimulate(store, str(shot_id), fields.revision, fields)

    @app.get("/api/shots/{shot_id}/revisions")
    def revisions(shot_id: UUID):
        return store.revisions(str(shot_id))

    @app.get("/api/shots/{shot_id}/revisions/{revision}")
    def revision(shot_id: UUID, revision: int):
        return store.revision(str(shot_id), revision)

    @app.get("/api/export")
    def export(fields: Annotated[ExportQuery, Query()]):
        return history_response(store.shots(fields), fields.format)

    @app.get("/api/shots/{shot_id}/export")
    def export_diagnostics(shot_id: UUID, format: ExportFormat = "json"):
        return diagnostic_response(store.shot(str(shot_id)), format)

    return app


app = create_app()
