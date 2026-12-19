import logging
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from threading import Event, Lock
from uuid import uuid4

from fastapi import UploadFile

from engines.vision import AnalysisCancelled, VisionError
from engines.vision.analysis import analyze_observations, measurement_issues, validate_calibration_video
from engines.vision.automatic import estimate_launch
from engines.vision.calibration import MAX_CALIBRATION_BYTES, MAX_VIEWS, MIN_VIEWS, calibrate, calibrate_plane
from engines.vision.media import MAX_FILE_BYTES, Video, declares_synthetic_origin, extract_frame, inspect_video, resolve_video_timing
from engines.vision.tracking import geometry

from .models import CalibrationRequest, CaptureRequest, CorrectionRequest, MeasurementRequest, PlaneCalibrationRequest, SimulationSettings
from .results import compose_result
from .store import Store, StoreError, now

LOG = logging.getLogger(__name__)
PHOTO_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MOVIE_EXTENSIONS = {".mp4", ".mov"}


def _client_name(filename: str | None) -> str:
    basename = PureWindowsPath(filename or "").name
    return "".join(character for character in basename if character.isprintable())[-180:]


def _save_upload(upload: UploadFile, destination: Path, limit: int) -> None:
    total = 0
    try:
        with destination.open("xb") as target:
            while chunk := upload.file.read(1024 * 1024):
                total += len(chunk)
                if total > limit:
                    raise StoreError(413, f"Le fichier dépasse {limit // 1024**2} Mio.")
                target.write(chunk)
    except OSError as exc:
        raise StoreError(507, "Impossible d’enregistrer le fichier sur le disque local.") from exc
    if not total:
        raise StoreError(422, "Le fichier transmis est vide.")


def calibration_payload(item: dict) -> dict:
    camera = item["camera"]
    return {
        "id": item["id"],
        "name": item["name"],
        "origin": item["origin"],
        "created_at": item["created_at"],
        "camera_notes": item["camera_notes"],
        "tee_height_mm": item["tee_height_mm"],
        "method": "reference_plane" if camera.get("model") == "homography" else "checkerboard",
        "camera": camera,
        **{key: camera[key] for key in ("width", "height", "reprojection_rmse_px", "pose_rmse_px", "quality")},
    }


def create_calibration(
    store: Store, fields: CalibrationRequest, images: list[UploadFile], pose: UploadFile
) -> dict:
    if not MIN_VIEWS <= len(images) <= MAX_VIEWS:
        raise StoreError(422, f"Importez entre {MIN_VIEWS} et {MAX_VIEWS} vues intrinsèques.")
    calibration_id = str(uuid4())
    directory = store.root / "calibrations" / calibration_id
    with TemporaryDirectory(dir=store.root) as staging:
        folder = Path(staging) / "images"
        folder.mkdir()
        paths = []
        for index, image in enumerate([pose, *images]):
            suffix = Path(_client_name(image.filename)).suffix.lower()
            if suffix not in PHOTO_EXTENSIONS:
                raise StoreError(422, "Choisissez des photos JPEG, PNG ou WebP pour le damier.")
            name = "pose" if index == 0 else f"intrinsic-{index:02}"
            path = folder / f"{name}{suffix}"
            _save_upload(image, path, MAX_CALIBRATION_BYTES)
            paths.append(path)
        camera = calibrate(
            paths[1:], paths[0], cols=fields.cols, rows=fields.rows, square_mm=fields.square_mm,
            tee_px=(fields.tee_x, fields.tee_y), target_right=fields.target_right,
            ball_diameter_mm=fields.ball_diameter_mm,
        )
        item = {
            "id": calibration_id, "name": fields.name, "created_at": now(), "origin": fields.origin,
            "camera_notes": fields.camera_notes, "tee_height_mm": fields.tee_height_mm,
            "camera": camera, "pose_name": paths[0].name,
        }
        folder.rename(directory)
        try:
            store.add_calibration(item)
        except Exception:
            directory.rename(folder)
            raise
    return calibration_payload(item)


def create_reference_calibration(store: Store, shot_id: str, fields: PlaneCalibrationRequest) -> dict:
    shot = store.shot(shot_id)
    if not shot["vision"] or fields.frame_index >= len(shot["vision"]["frames"]):
        raise StoreError(422, "Choisissez une image de la vidéo après son analyse.")
    camera = calibrate_plane(
        shot["vision"]["metadata"], fields.reference_px, fields.tee_px, width_mm=fields.width_mm,
        height_mm=fields.height_mm, target_right=fields.target_right, ball_diameter_mm=fields.ball_diameter_mm,
    )
    geometry(camera)
    camera["reference_source"] = {"shot_id": shot_id, "frame_index": fields.frame_index}
    shot_folder = store.media_path(shot_id)
    png = extract_frame(shot_folder, fields.frame_index)
    item = {
        "id": str(uuid4()), "name": fields.name, "created_at": now(), "origin": shot["origin"],
        "camera_notes": "Rectangle mesuré dans le plan de frappe, pointé sur une image de la vidéo.",
        "tee_height_mm": fields.tee_height_mm, "camera": camera, "pose_name": "pose.png",
    }
    directory = store.root / "calibrations" / item["id"]
    directory.mkdir()
    pose = directory / item["pose_name"]
    try:
        pose.write_bytes(png)
        store.add_calibration(item)
    except Exception:
        pose.unlink(missing_ok=True)
        directory.rmdir()
        raise
    return calibration_payload(item)


class AnalysisJobs:
    def __init__(self, store: Store):
        self.store = store
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="golf-analysis")
        self.active: dict[str, Event] = {}
        self.lock = Lock()

    def submit_capture(self, fields: CaptureRequest, upload: UploadFile) -> dict:
        calibration_id = str(fields.calibration_id) if fields.calibration_id is not None else None
        self.store.club(fields.club_id)
        origin = (self.store.capture_origin(str(fields.session_id), fields.club_id, calibration_id)
                  if fields.session_id is not None else None)
        filename = _client_name(upload.filename)
        suffix = Path(filename).suffix.lower()
        if suffix not in MOVIE_EXTENSIONS:
            raise StoreError(422, "Choisissez une séquence MP4 ou MOV.")

        shot = {
            **fields.model_dump(mode="json"), "id": str(uuid4()), "origin": origin,
            "filename": filename, "created_at": now(), "media_name": f"source{suffix}",
        }
        folder = self.store.root / "shots" / shot["id"]
        folder.mkdir()
        source = folder / shot["media_name"]
        try:
            _save_upload(upload, source, MAX_FILE_BYTES)
            synthetic = declares_synthetic_origin(source)
            if origin is None:
                shot["origin"] = "SYNTHETIC" if synthetic else "REAL"
                if calibration_id and self.store.calibration(calibration_id)["origin"] != shot["origin"]:
                    raise StoreError(422, "La vidéo et la calibration doivent avoir la même origine.")
            elif origin == "REAL" and synthetic:
                raise StoreError(422, "Cette vidéo est marquée comme synthétique. Choisissez une session de validation.")
            response = self.store.enqueue(shot)
        except Exception:
            source.unlink(missing_ok=True)
            folder.rmdir()
            raise
        self._submit(shot)
        return response

    def submit_demo(self) -> dict:
        shot = {
            "id": str(uuid4()), "session_id": str(uuid4()), "calibration_id": str(uuid4()),
            "club_id": "iron-7", "origin": "SYNTHETIC", "filename": "frappe-synthetique.mp4",
            "created_at": now(), "media_name": "source.mp4", "timing_mode": "native",
            "capture_fps": None, "timing_attested": True, "detection_mode": "hybrid",
        }
        response = self.store.enqueue(shot, demo=True)
        self._submit(shot, demo=True)
        return response

    def _submit(self, shot: dict, demo: bool = False) -> None:
        shot_id = shot["id"]
        event = Event()
        with self.lock:
            self.active[shot_id] = event
            try:
                self.executor.submit(self._run, shot, event, demo)
            except RuntimeError as exc:
                self.active.pop(shot_id, None)
                self.store.fail(shot_id, "Le service d’analyse vient de s’arrêter.")
                raise StoreError(503, "Le service d’analyse vient de s’arrêter.") from exc

    def cancel(self, shot_id: str) -> dict:
        response = self.store.cancel(shot_id)
        with self.lock:
            event = self.active.get(shot_id)
            if event:
                event.set()
        return response

    def shutdown(self) -> None:
        with self.lock:
            stopping = list(self.active.items())
            for _, event in stopping:
                event.set()
        for shot_id, _ in stopping:
            self.store.fail(shot_id, "Analyse interrompue à la fermeture de l’application.")
        self.executor.shutdown(wait=True, cancel_futures=True)

    def _prepare_demo(self, shot: dict, source: Path, event: Event) -> dict:
        from tools.synthetic.generator import generate_dataset

        self.store.progress(shot["id"], 0.02)
        source.parent.mkdir(parents=True, exist_ok=True)
        dataset = generate_dataset(source.parent / "synthetic")
        if event.is_set():
            raise AnalysisCancelled("Analyse annulée.")
        pose = Path(dataset["pose_image"])
        camera = calibrate(
            [Path(path) for path in dataset["intrinsic_images"]], pose, **dataset["calibration_args"],
        )
        if event.is_set():
            raise AnalysisCancelled("Analyse annulée.")
        shutil.copyfile(dataset["file"], source)
        directory = self.store.root / "calibrations" / shot["calibration_id"]
        directory.mkdir()
        pose_name = f"pose{pose.suffix.lower()}"
        shutil.copyfile(pose, directory / pose_name)
        self.store.complete_demo_calibration(shot["calibration_id"], camera, pose_name)
        self.store.progress(shot["id"], 0.2)
        return dataset["truth"]

    def _run(self, shot: dict, event: Event, demo: bool) -> None:
        shot_id = shot["id"]
        try:
            if not self.store.start(shot_id):
                return
            source = self.store.media_path(shot_id)
            truth = self._prepare_demo(shot, source, event) if demo else None
            calibration = self.store.calibration(shot["calibration_id"]) if shot["calibration_id"] else None
            start = 0.2 if demo else 0.02
            previous = start

            def progress(amount: float) -> None:
                nonlocal previous
                fraction = start + (0.78 - start) * amount
                if fraction > previous + 0.015:
                    self.store.progress(shot_id, fraction)
                    previous = fraction

            video = inspect_video(source, cancelled=event.is_set)
            self.store.record_inspection(shot_id, video.metadata)
            issues = {}
            try:
                video = resolve_video_timing(video, shot["timing_mode"], shot["capture_fps"],
                                             source="synthetic_manifest" if demo else None)
            except VisionError as error:
                issues["timing"] = {"code": "timing_selection_invalid", "message": str(error)}
            if calibration:
                try:
                    validate_calibration_video(calibration["camera"], video.metadata)
                    if video.times_s is not None:
                        geometry(calibration["camera"])
                except VisionError as error:
                    issues["calibration"] = {"code": "calibration_incompatible", "message": str(error)}
                    calibration = None
            vision = analyze_observations(source, video, calibration["camera"] if calibration else None,
                                          detection_mode=shot["detection_mode"], progress=progress, cancelled=event.is_set)
            self.store.progress(shot_id, 0.8)
            if not calibration and not issues:
                vision = estimate_launch(vision)
            vision["measurement_issues"] = [
                issues.pop(issue["code"].split("_", 1)[0], issue) for issue in vision["measurement_issues"]
            ] + list(issues.values())
            vision["calibration_id"] = calibration["id"] if calibration else None
            if not event.is_set():
                club = self.store.club(shot["club_id"])
                if vision.get("launch"):
                    self.store.progress(shot_id, 0.92)
                result = compose_result(vision, calibration, SimulationSettings(spin_source="club"), club)
                self.store.finish(shot_id, result, truth)
        except AnalysisCancelled:
            try:
                self.store.cancel(shot_id)
            except StoreError:
                pass
        except VisionError as exc:
            self.store.fail(shot_id, str(exc))
        except Exception:
            LOG.exception("Unhandled analysis failure for shot %s", shot_id)
            self.store.fail(shot_id, "L’analyse a échoué. Réessayez avec la vidéo d’origine du téléphone.")
        finally:
            with self.lock:
                self.active.pop(shot_id, None)


def _editable_shot(store: Store, shot_id: str, revision: int) -> dict:
    shot = store.shot(shot_id)
    if shot["status"] != "completed" or shot["vision"] is None:
        raise StoreError(409, "Attendez la fin de l’analyse.")
    if revision != shot["revision"]:
        raise StoreError(409, "La frappe a changé. Rechargez son résultat avant de modifier.")
    return shot


def _update_observation(vision: dict, video: Video, camera: dict | None) -> dict:
    if len(vision["frames"]) != len(video.pts_s):
        raise VisionError("La séquence enregistrée a changé. Importez à nouveau la vidéo.")
    issues = measurement_issues(video.metadata, camera)
    clean = {key: value for key, value in vision.items() if key not in ("automatic", "club_reference")}
    return {
        **clean, "metadata": video.metadata, "measurement_issues": issues, "launch": None,
        "quality": {**vision["quality"], "fit_rmse_m": None, "timing_interval_s": None},
        "frames": [
            {**{k: v for k, v in frame.items() if k not in ("estimated_t_s", "fit_accepted")},
             "point_m": None, "residual_m": None,
             "t_s": float(video.times_s[index]) if video.times_s is not None else None}
            for index, frame in enumerate(vision["frames"])
        ],
    }


def measure_shot(store: Store, shot_id: str, fields: MeasurementRequest) -> dict:
    shot = _editable_shot(store, shot_id, fields.revision)
    calibration_id = str(fields.calibration_id) if fields.calibration_id is not None else None
    store.capture_origin(shot["session_id"], shot["club_id"], calibration_id)
    calibration = store.calibration(calibration_id) if calibration_id else None
    camera = calibration["camera"] if calibration else None
    source = store.media_path(shot_id)
    video = inspect_video(source)
    video = resolve_video_timing(video, fields.timing_mode, fields.capture_fps)
    if camera:
        validate_calibration_video(camera, video.metadata)

    previous = shot["vision"]
    can_measure = camera is not None and video.times_s is not None
    if can_measure or previous["quality"].get("projected"):
        vision = analyze_observations(source, video, camera, detection_mode=shot["detection_mode"])
        if can_measure and not vision["launch"] and previous.get("observed") and not previous["quality"].get("projected"):
            reason = vision["reason"]
            vision = _update_observation(previous, video, camera)
            vision["measurement_issues"].append({"code": "projection_unavailable", "message": reason})
        else:
            vision["tracking_revision"] = fields.revision + 1
    else:
        vision = _update_observation(previous, video, camera)
    if not camera:
        vision = estimate_launch(vision)
    vision["calibration_id"] = calibration_id
    settings = SimulationSettings.model_validate(shot["simulation_settings"])
    processing = fields.model_dump(mode="json", exclude={"revision"})
    club = store.club(shot["club_id"])
    return store.revise(shot_id, fields.revision, compose_result(vision, calibration, settings, club),
                        processing=processing)


def correct(store: Store, shot_id: str, correction: CorrectionRequest) -> dict:
    from engines.vision.analysis import refit

    shot = _editable_shot(store, shot_id, correction.revision)
    if not shot["calibration_id"] or not shot["vision"]["quality"].get("projected"):
        raise StoreError(422, "La correction de l’ajustement physique demande une analyse calibrée.")
    calibration = store.calibration(shot["calibration_id"])
    camera = calibration["camera"]
    if correction.x_px is not None and (
        correction.x_px >= camera["width"] or correction.y_px >= camera["height"]
    ):
        raise StoreError(422, "Placez la correction à l’intérieur de l’image.")
    frame = next(
        (frame for frame in shot["vision"]["frames"] if frame["index"] == correction.frame_index), None
    )
    if frame is None:
        raise StoreError(422, "Cette image est absente de la séquence analysée.")

    action = {
        **correction.model_dump(exclude={"revision"}), "revision": shot["revision"] + 1,
        "created_at": now(), "before_point_px": frame.get("point_px"),
        "before_accepted": frame["accepted"],
    }
    base = shot["vision"].get("tracking_revision", 0)
    edits = {
        edit["frame_index"]: None if edit["x_px"] is None else (edit["x_px"], edit["y_px"])
        for edit in [*shot["corrections"], action] if edit["revision"] > base
    }
    original = store.revision(shot_id, base)
    vision = refit(original["vision"], camera, edits)
    vision.update(tracking_revision=base, calibration_id=shot["calibration_id"], measurement_issues=[])
    settings = SimulationSettings.model_validate(shot["simulation_settings"])
    result = compose_result(vision, calibration, settings, store.club(shot["club_id"]))
    return store.revise(shot_id, correction.revision, result, action)


def resimulate(store: Store, shot_id: str, revision: int, settings: SimulationSettings) -> dict:
    shot = _editable_shot(store, shot_id, revision)
    calibration = store.calibration(shot["calibration_id"]) if shot["calibration_id"] else None
    result = compose_result(shot["vision"], calibration, settings, store.club(shot["club_id"]))
    if not result["simulations"]:
        raise StoreError(422, result["metrics"]["carry_m"]["quality"][0])
    return store.revise(shot_id, revision, result)
