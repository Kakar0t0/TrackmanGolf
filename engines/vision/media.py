"""FFprobe presentation timestamps and FFmpeg frames in identical display order."""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event, Thread
from time import monotonic
from typing import Callable, Iterator

import numpy as np

from . import AnalysisCancelled, VisionError

MAX_DURATION_S = 20.0
MAX_FRAMES = 5000
MAX_PIXELS = 8_500_000
MAX_FILE_BYTES = 400 * 1024**2


def binary(name: str) -> str:
    executable = os.environ.get(f"GOLF_{name.upper()}") or shutil.which(name)
    if not executable:
        raise VisionError(f"{name} est introuvable. Exécutez le script d’installation.")
    return executable


def check_cancelled(cancelled: Callable[[], bool] | None) -> None:
    if cancelled is not None and cancelled():
        raise AnalysisCancelled("Analyse annulée.")


def _input(path: Path) -> str:
    path = Path(path)
    if path.suffix.lower() not in {".mp4", ".mov"} or not path.is_file():
        raise VisionError("Sélectionnez un fichier vidéo MP4 ou MOV.")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise VisionError("La vidéo dépasse la limite de 400 Mio.")
    return str(path.resolve())


def _run(arguments: list[str], failure: str, cancelled: Callable[[], bool] | None = None,
         timeout: float = 60.0) -> bytes:
    try:
        with subprocess.Popen(
            arguments, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as process:
            deadline = monotonic() + timeout
            try:
                while True:
                    check_cancelled(cancelled)
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        raise VisionError("Le traitement vidéo a dépassé le temps autorisé.")
                    try:
                        output, _ = process.communicate(timeout=min(0.25, remaining))
                        break
                    except subprocess.TimeoutExpired:
                        continue
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()
            if process.returncode:
                raise VisionError(failure)
            return output
    except OSError as error:
        raise VisionError("Impossible de démarrer le décodeur vidéo local.") from error


def _probe(path: Path, arguments: list[str], cancelled: Callable[[], bool] | None, timeout: float = 60.0) -> dict:
    response = _run(
        [binary("ffprobe"), "-v", "error", "-f", "mov", "-protocol_whitelist", "file",
         "-select_streams", "v:0", "-of", "json", *arguments, "-i", _input(path)],
        "Le conteneur vidéo est illisible ou incomplet.", cancelled, timeout,
    )
    try:
        return json.loads(response)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise VisionError("Les métadonnées vidéo sont illisibles.") from error


def declares_synthetic_origin(path: Path) -> bool:
    """Recognize the local generator's provenance marker without decoding frames."""
    try:
        tags = _probe(path, ["-show_entries", "format_tags=golf_origin"], None, timeout=8)
    except VisionError:
        # A failed probe is handled by analysis with the complete timing diagnostics.
        return False
    return tags.get("format", {}).get("tags", {}).get("golf_origin") == "SYNTHETIC"


def _rate(value: str | None) -> float | None:
    try:
        rate = float(Fraction(value))
    except (ValueError, TypeError, ZeroDivisionError, OverflowError):
        return None
    return rate if math.isfinite(rate) and rate > 0 else None


def _display_rotation(stream: dict) -> int:
    rotation = 0.0
    for data in stream.get("side_data_list", []):
        if "rotation" not in data:
            continue
        try:
            rotation = float(data["rotation"])
            lines = data.get("displaymatrix", "").strip().splitlines()
            if lines:
                horizontal = [int(value) for value in lines[0].split(":")[1].split()]
                vertical = [int(value) for value in lines[1].split(":")[1].split()]
                determinant = horizontal[0] * vertical[1] - horizontal[1] * vertical[0]
                if determinant <= 0:
                    raise VisionError("La matrice d’orientation vidéo inverse l’image.")
        except (ValueError, TypeError, IndexError) as error:
            if isinstance(error, VisionError):
                raise
            raise VisionError("La rotation vidéo est illisible.") from error
        break
    if not math.isfinite(rotation) or abs(rotation - 90 * round(rotation / 90)) > 0.01:
        raise VisionError("La rotation doit être un multiple de 90 degrés.")
    return int(round(rotation)) % 360


def _number(value: str | float | None) -> float | None:
    try:
        result = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return result if math.isfinite(result) else None


@dataclass(frozen=True)
class Video:
    metadata: dict
    pts_s: np.ndarray
    times_s: np.ndarray | None = None


def physical_timestamps(pts_s: np.ndarray, tick_s: float, mode: str,
                        capture_fps: float | None) -> tuple[np.ndarray, bool, float]:
    """Resolve physical timing only after the caller attests the source format."""
    pts_s = np.asarray(pts_s, dtype=float)
    intervals = np.diff(pts_s)
    if len(pts_s) < 4 or not np.isfinite(pts_s).all() or np.any(intervals <= 0):
        raise VisionError("Les horodatages vidéo sont absents, dupliqués ou incohérents.")
    median = float(np.median(intervals))
    variable = bool(np.any(np.abs(intervals - median) > max(2 * tick_s, 0.02 * median)))
    if mode == "native" and capture_fps is None:
        times = pts_s - pts_s[0]
    elif mode == "capture_fps":
        if capture_fps is None or not math.isfinite(capture_fps) or not 1 <= capture_fps <= 1000:
            raise VisionError("Renseignez la fréquence physique d’acquisition connue.")
        if variable:
            raise VisionError("La cadence enregistrée varie. Un facteur de ralenti constant est insuffisant.")
        times = np.arange(len(pts_s), dtype=float) / capture_fps
    else:
        raise VisionError("Confirmez une chronologie native ou la cadence physique d’un export uniforme.")
    return times, variable, float(1 / np.median(np.diff(times)))


def inspect_video(path: Path, *, cancelled: Callable[[], bool] | None = None) -> Video:
    """Inspect the encoded sequence. Presentation timestamps alone do not prove acquisition time."""
    header = _probe(path, ["-show_streams", "-show_format"], cancelled)
    streams = header.get("streams", [])
    if len(streams) != 1 or streams[0].get("disposition", {}).get("attached_pic"):
        raise VisionError("Aucune piste vidéo exploitable dans ce fichier.")
    stream = streams[0]
    container = header.get("format", {})
    codec = stream.get("codec_name")
    if codec not in {"h264", "hevc"}:
        raise VisionError("Le codec vidéo doit être H.264 ou H.265.")
    if stream.get("sample_aspect_ratio") not in {None, "1:1", "0:1", "N/A"}:
        raise VisionError("Les pixels vidéo doivent être carrés.")
    width, height = stream.get("width", 0), stream.get("height", 0)
    if not (32 <= width <= 4096 and 32 <= height <= 4096 and width * height <= MAX_PIXELS):
        raise VisionError("La résolution vidéo dépasse les dimensions prises en charge.")
    duration = _number(stream.get("duration"))
    if duration is None:
        duration = _number(container.get("duration"))
    if duration is not None and duration > MAX_DURATION_S:
        raise VisionError("Conservez une courte vidéo originale de 20 s au maximum.")
    tick = _rate(stream.get("time_base"))
    rotation = _display_rotation(stream)
    frame_data = _probe(path, [
        "-read_intervals", f"%+#{MAX_FRAMES + 2}", "-show_frames",
        "-show_entries", "frame=pts,best_effort_timestamp,width,height,repeat_pict",
    ], cancelled).get("frames", [])
    if len(frame_data) > MAX_FRAMES:
        raise VisionError("La vidéo contient trop d’images. Réduisez la durée de la capture.")
    if not frame_data:
        raise VisionError("Le fichier ne contient aucune image vidéo décodable.")
    if any((frame.get("width"), frame.get("height")) != (width, height) for frame in frame_data):
        raise VisionError("La résolution varie pendant la lecture de la vidéo.")
    # Best-effort timestamps can be interpolated by the decoder. Keep missing source PTS missing.
    pts = np.asarray([
        _number(frame.get("pts")) for frame in frame_data
    ], dtype=np.float64) * (tick if tick is not None else np.nan)
    finite_pts = pts[np.isfinite(pts)]
    if len(finite_pts) > 1 and np.ptp(finite_pts) > MAX_DURATION_S:
        raise VisionError("Les horodatages couvrent plus de 20 s. Raccourcissez la vidéo.")
    if duration is not None and duration <= 0:
        duration = None
    presentation_rate = None
    variable = None
    timing_error = None
    if tick is None:
        timing_error = "L’unité des horodatages est indisponible."
    elif len(finite_pts) != len(pts):
        timing_error = "Il manque des horodatages source pour certaines images."
    else:
        try:
            _, variable, presentation_rate = physical_timestamps(pts, tick, "native", None)
        except VisionError as error:
            timing_error = str(error)
    repeated = any(frame.get("repeat_pict", 0) for frame in frame_data)
    if repeated:
        timing_error = "La vidéo contient des images répétées par le décodeur."
    display_width, display_height = (height, width) if rotation in {90, 270} else (width, height)
    stream_tags = stream.get("tags", {})
    container_tags = container.get("tags", {})
    notes = []
    if variable:
        notes.append("Cadence de présentation variable.")
    tags = {key.lower(): value for key, value in (stream_tags | container_tags).items()}
    text_tags = " ".join(f"{key} {value}" for key, value in tags.items()).lower()
    capture_rate_hint = _number(tags.get("com.android.capture.fps"))
    if capture_rate_hint is not None and not 1 <= capture_rate_hint <= 1000:
        capture_rate_hint = None
    rate_discrepancy = (capture_rate_hint is not None and presentation_rate is not None
                        and abs(capture_rate_hint - presentation_rate) > 0.05 * presentation_rate)
    if capture_rate_hint is not None:
        notes.append(f"Cadence configurée signalée par Android · {capture_rate_hint:g} i/s.")
    if rate_discrepancy:
        notes.append("La cadence de présentation diffère de la cadence configurée dans les métadonnées.")
    slow_motion = any(hint in text_tags for hint in (
        "slow motion", "slow-motion", "slow_motion", "slo-mo", "slomo", "com.apple.quicktime.slow",
    )) or bool(rate_discrepancy and capture_rate_hint > presentation_rate)
    if slow_motion:
        notes.append("Métadonnée évoquant un ralenti.")
    processing_hint = any(hint in text_tags for hint in (
        "lavf", "lavc", "handbrake", "ffmpeg", "capcut", "adobe", "davinci", "libx264", "libx265",
    ))
    editing_hint = any(hint in text_tags for hint in (
        "handbrake", "capcut", "clipchamp", "adobe", "davinci", "imovie", "final cut", "time-lapse", "timelapse",
    ))
    processing_hint = processing_hint or editing_hint
    camera_identity = bool((tags.get("make") and tags.get("model")) or
                           (tags.get("com.apple.quicktime.make") and tags.get("com.apple.quicktime.model")))
    if processing_hint:
        notes.append("Un encodeur ou un logiciel d’export est signalé dans les métadonnées.")
    options = []
    if timing_error is None:
        if not slow_motion and not rate_discrepancy:
            options.append("native")
        if not variable:
            options.append("capture_fps")
        if not options:
            timing_error = "Le changement de cadence et les intervalles variables exigent le fichier original."
    if duration is None:
        notes.append("Durée non renseignée dans le conteneur.")
    if timing_error:
        notes.append(timing_error)
    brand = str(container_tags.get("major_brand", "")).strip().lower()
    media_format = "MOV" if brand == "qt" else "MP4" if brand.startswith(("mp4", "iso", "avc")) else "ISO BMFF (MP4/MOV)"
    metadata = {
        "width": display_width, "height": display_height,
        "coded_width": width, "coded_height": height,
        "rotation_deg": rotation, "codec": codec, "duration_s": duration,
        "format": media_format, "container_format": container.get("format_name"),
        "nominal_fps": _rate(stream.get("avg_frame_rate")),
        "stream_fps": _rate(stream.get("r_frame_rate")),
        "presentation_fps": presentation_rate, "physical_fps": None, "frame_count": len(pts),
        "variable_frame_rate": variable, "timing_mode": "auto",
        "capture_fps": None, "capture_rate_hint": capture_rate_hint, "time_base_s": tick,
        "missing_pts": len(pts) - len(finite_pts), "capture_rate_discrepancy": rate_discrepancy,
        "repeated_pictures": repeated, "slow_motion_indicated": slow_motion, "processing_indicated": processing_hint,
        "editing_indicated": editing_hint, "camera_identified": camera_identity,
        "timing_state": "needs_input" if options else "unusable",
        "timing_source": None, "timing_options": options, "timing_error": timing_error,
        "tags": {"stream": stream_tags, "container": container_tags},
        "timing_notes": notes,
    }
    return Video(metadata, pts)


def resolve_video_timing(video: Video, mode: str, capture_fps: float | None = None, *,
                         source: str | None = None) -> Video:
    if mode == "auto":
        return video
    metadata = video.metadata
    if mode == "native" and metadata["slow_motion_indicated"]:
        raise VisionError("Les métadonnées évoquent un ralenti. Importez l’original ou indiquez la cadence d’un export uniforme.")
    if mode == "native" and metadata["capture_rate_discrepancy"]:
        raise VisionError("La cadence configurée et la cadence de présentation diffèrent. Vérifiez le fichier d’origine.")
    if metadata["timing_error"]:
        raise VisionError(metadata["timing_error"])
    times, _, rate = physical_timestamps(video.pts_s, metadata["time_base_s"], mode, capture_fps)
    note = ("Cadence d’acquisition déclarée pour un export uniforme image pour image."
            if mode == "capture_fps" else "Correspondance des horodatages avec l’acquisition établie pour ce calcul.")
    return Video({
        **metadata, "timing_mode": mode, "capture_fps": capture_fps, "physical_fps": rate,
        "timing_state": "available", "timing_source": source or f"declared_{mode}",
        "timing_notes": [*metadata["timing_notes"], note],
    }, video.pts_s, times)


def probe_video(path: Path, *, timing_mode: str, capture_fps: float | None = None,
                cancelled: Callable[[], bool] | None = None) -> Video:
    return resolve_video_timing(inspect_video(path, cancelled=cancelled), timing_mode, capture_fps)


def _decode(path: Path) -> list[str]:
    return [
        binary("ffmpeg"), "-nostdin", "-v", "error", "-xerror", "-threads", "2",
        "-protocol_whitelist", "file", "-f", "mov", "-i", _input(path),
        "-map", "0:v:0", "-an", "-sn", "-dn", "-fps_mode", "passthrough",
        "-filter_threads", "1",
    ]


def iter_frames(path: Path, video: Video,
                cancelled: Callable[[], bool] | None = None) -> Iterator[np.ndarray]:
    width = video.metadata["width"]
    height = video.metadata["height"]
    frame_size = width * height
    command = [*_decode(path), "-pix_fmt", "gray", "-threads", "1", "-f", "rawvideo", "pipe:1"]
    try:
        process = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
    except OSError as error:
        raise VisionError("Impossible de démarrer le décodeur FFmpeg.") from error
    stop = Event()
    buffers: Queue[bytes] = Queue(maxsize=2)

    def read_worker() -> None:
        while not stop.is_set():
            try:
                buffer = process.stdout.read(frame_size)
            except OSError:
                buffer = b""
            while not stop.is_set():
                try:
                    buffers.put(buffer, timeout=0.1)
                    break
                except Full:
                    continue
            if len(buffer) != frame_size:
                break

    thread = Thread(target=read_worker, daemon=True)
    thread.start()
    try:
        for index in range(len(video.pts_s) + 1):
            deadline = monotonic() + 20
            while True:
                check_cancelled(cancelled)
                try:
                    buffer = buffers.get(timeout=0.1)
                    break
                except Empty:
                    if monotonic() > deadline:
                        raise VisionError("FFmpeg n’a pas décodé l’image dans le délai prévu.")
            if not buffer and index == len(video.pts_s):
                if process.wait(timeout=5) == 0:
                    return
                raise VisionError("FFmpeg a signalé un échec au décodage.")
            if len(buffer) != frame_size or index == len(video.pts_s):
                raise VisionError("Le nombre d’images décodées ne correspond pas aux horodatages.")
            yield np.frombuffer(buffer, dtype=np.uint8).reshape((height, width))
    finally:
        stop.set()
        if process.poll() is None:
            process.kill()
        process.wait()
        thread.join(timeout=1)
        process.stdout.close()


def extract_frame(path: Path, frame_index: int) -> bytes:
    if type(frame_index) is not int or not 0 <= frame_index < MAX_FRAMES:
        raise VisionError("Cet index d’image est invalide.")
    frame = _run(
        [*_decode(path), "-vf", f"select=eq(n\\,{frame_index})", "-frames:v", "1",
         "-c:v", "png", "-threads", "1", "-f", "image2pipe", "pipe:1"],
        "L’image demandée ne peut pas être décodée.",
    )
    if not frame.startswith(b"\x89PNG\r\n\x1a\n"):
        raise VisionError("L’image demandée est absente.")
    return frame
