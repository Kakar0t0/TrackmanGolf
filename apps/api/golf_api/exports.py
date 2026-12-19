import csv
import io
import json

from fastapi.responses import Response

from .models import ExportFormat


def _csv_text(value: str | None) -> str:
    if not value:
        return ""
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\r", "\n", "\t")):
        return "'" + value
    return value


def history_response(shots: list[dict], export_format: ExportFormat) -> Response:
    if export_format == "json":
        payload = {
            "schema_version": 1,
            "real": [shot for shot in shots if shot["origin"] == "REAL"],
            "synthetic": [shot for shot in shots if shot["origin"] == "SYNTHETIC"],
        }
        return _attachment(json.dumps(payload, ensure_ascii=False), "golf-historique.json", "application/json")

    content = io.StringIO(newline="")
    writer = csv.writer(content)
    writer.writerow(
        [
            "shot_id", "session_id", "club_id", "calibration_id", "origin", "created_at", "filename",
            "shot_status", "error", "revision", "metric", "value", "unit", "metric_status", "uncertainty",
            "method", "algorithm_version", "assumptions", "quality",
        ]
    )
    for shot in shots:
        common = [
            shot["id"], shot["session_id"], shot["club_id"], shot["calibration_id"], shot["origin"],
            shot["created_at"], _csv_text(shot["filename"]), shot["status"], _csv_text(shot["error"]),
            shot["revision"],
        ]
        if not shot["metrics"]:
            writer.writerow([*common, *([""] * 9)])
        for name, value in shot["metrics"].items():
            writer.writerow([
                *common, name, value["value"], value["unit"], value["status"], value["uncertainty"],
                _csv_text(value["method"]), value["algorithm_version"],
                json.dumps(value["assumptions"], ensure_ascii=False),
                json.dumps(value["quality"], ensure_ascii=False),
            ])
    return _attachment("\ufeff" + content.getvalue(), "golf-historique.csv", "text/csv")


def diagnostic_response(shot: dict, export_format: ExportFormat) -> Response:
    if export_format == "json":
        payload = {"schema_version": 1, **shot}
        return _attachment(json.dumps(payload, ensure_ascii=False), "golf-diagnostic.json", "application/json")

    content = io.StringIO(newline="")
    writer = csv.writer(content)
    fields = ("index", "pts_s", "t_s", "estimated_t_s", "point_px", "displacement_px", "step_px",
              "span_px", "stationary_point_px", "point_m", "accepted", "fit_accepted", "residual_m",
              "candidates_px", "search_roi_px")
    writer.writerow(("shot_id", "origin", "revision", *fields))
    for frame in (shot["vision"] or {}).get("frames", []):
        values = [frame.get(key) for key in fields]
        writer.writerow([
            shot["id"], shot["origin"], shot["revision"],
            *(json.dumps(value) if isinstance(value, (list, dict, tuple)) else value for value in values),
        ])
    return _attachment("\ufeff" + content.getvalue(), "golf-diagnostic.csv", "text/csv")


def _attachment(content: str, filename: str, media_type: str) -> Response:
    return Response(
        content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
