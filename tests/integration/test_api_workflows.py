import csv
import io
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event
from time import monotonic, sleep
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from apps.api.golf_api.main import create_app
from apps.api.golf_api.service import AnalysisJobs
from apps.api.golf_api.store import SCHEMA
from engines.vision import AnalysisCancelled, VisionError
from engines.vision.media import binary
from tools.synthetic.generator import generate_dataset

BASE = "http://127.0.0.1"


@pytest.fixture
def api(tmp_path):
    with TestClient(create_app(tmp_path / "api"), base_url=BASE) as client:
        yield client


@pytest.fixture(scope="module")
def video_tools():
    for tool in ("ffmpeg", "ffprobe"):
        try:
            path = binary(tool)
        except VisionError:
            pytest.skip(f"{tool} absent. Exécuter scripts/test.ps1 après l’installation.")
        if not Path(path).is_file():
            pytest.skip(f"Le binaire {tool} est absent.")


def _finished(client, shot_id, timeout=60):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        response = client.get(f"/api/shots/{shot_id}")
        assert response.status_code == 200
        shot = response.json()
        if shot["status"] in {"completed", "failed", "cancelled"}:
            return shot
        sleep(0.1)
    pytest.fail("L’analyse n’a pas atteint un état terminal.")


def test_sessions_and_clubs_persist_across_restart(tmp_path):
    directory = tmp_path / "golf"
    with TestClient(create_app(directory), base_url=BASE) as client:
        session = client.post("/api/sessions", json={"name": "Montage latéral"})
        club = client.post("/api/clubs", json={"name": "Mon fer 3", "category": "IRON"})
        assert session.status_code == club.status_code == 201
        assert session.json()["origin"] == "REAL"
        assert session.json()["shot_count"] == 0
        assert client.post("/api/clubs", json={"name": "Mon fer 3", "category": "IRON"}).status_code == 409
        assert client.post("/api/sessions", json={"name": "  "}).status_code == 422
    with TestClient(create_app(directory), base_url=BASE) as client:
        assert client.get("/api/sessions").json() == [session.json()]
        assert any(item == club.json() for item in client.get("/api/clubs").json())


def test_request_validation_and_local_origin(api):
    response = api.post(
        "/api/sessions", json={"name": "Test"}, headers={"Origin": "https://example.org"},
    )
    assert response.status_code == 403
    assert api.get("/api/sessions").json() == []
    assert api.get("/api/shots?from_date=2026-04-04&to_date=2026-03-03").status_code == 422
    assert api.get("/api/shots?origin=unknown").status_code == 422
    assert api.post(
        "/api/shots", headers={"Content-Length": str(1024**3)}, content=b"x",
    ).status_code == 413


def test_legacy_database_preserves_calibrations_and_revisions(tmp_path):
    root = tmp_path / "existing-data"
    root.mkdir()
    session_id, shot_id, calibration_id = (str(uuid4()) for _ in range(3))
    created = "2026-01-02T03:04:05.000+00:00"
    legacy = SCHEMA.replace(
        "calibration_id TEXT REFERENCES calibrations(id)",
        "calibration_id TEXT NOT NULL REFERENCES calibrations(id)",
    ).replace(", media_metadata TEXT", "")
    with closing(sqlite3.connect(root / "golf.sqlite3")) as connection, connection:
        connection.executescript(legacy)
        connection.execute("INSERT INTO sessions VALUES (?, 'Montage', 'REAL', ?)", (session_id, created))
        connection.execute("INSERT INTO clubs VALUES ('iron-7', 'Fer 7', 'IRON', ?)", (created,))
        connection.execute(
            "INSERT INTO calibrations VALUES (?, 'Profil', 'REAL', ?, '', 0, '{}', 'pose.png')",
            (calibration_id, created),
        )
        connection.execute(
            """INSERT INTO shots (id, session_id, club_id, calibration_id, origin, filename, created_at, status,
                media_name, timing_mode, timing_attested, detection_mode)
            VALUES (?, ?, 'iron-7', ?, 'REAL', 'original.mp4', ?, 'completed', 'source.mp4', 'native', 1, 'hybrid')""",
            (shot_id, session_id, calibration_id, created),
        )
        connection.execute(
            "INSERT INTO shot_revisions VALUES (?, 0, ?, ?, '{}', '{}', '{}', NULL)",
            (shot_id, created, '{"legacy":true}'),
        )
    with TestClient(create_app(root), base_url=BASE) as client:
        old_shot = client.get(f"/api/shots/{shot_id}").json()
        assert old_shot["vision"] == {"legacy": True}
        assert old_shot["calibration_id"] == calibration_id
        assert old_shot["media_metadata"] is None
        with closing(sqlite3.connect(root / "golf.sqlite3")) as connection:
            assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
            columns = {row[1]: row for row in connection.execute("PRAGMA table_info(shots)")}
            assert columns["calibration_id"][3] == 0


def test_calibration_import_and_corrupt_video(api, tmp_path, video_tools):
    dataset = generate_dataset(tmp_path / "fixture")
    calibration = dataset["calibration_args"]
    fields = {
        "name": "Montage de test de l’import",
        "rows": str(calibration["rows"]),
        "cols": str(calibration["cols"]),
        "square_mm": str(calibration["square_mm"]),
        "tee_x": str(calibration["tee_px"][0]),
        "tee_y": str(calibration["tee_px"][1]),
    }
    files = [
        ("intrinsic_images", (Path(path).name, Path(path).read_bytes(), "image/png"))
        for path in dataset["intrinsic_images"]
    ]
    pose = Path(dataset["pose_image"])
    files.append(("pose_image", (pose.name, pose.read_bytes(), "image/png")))
    response = api.post("/api/calibrations", data=fields, files=files)
    assert response.status_code == 201, response.text
    calibrated = response.json()
    assert calibrated["quality"]["valid"]
    assert calibrated["reprojection_rmse_px"] < 1.5
    assert api.get(f"/api/calibrations/{calibrated['id']}/pose").content == pose.read_bytes()

    session = api.post("/api/sessions", json={"name": "Test d’import"}).json()
    fields = {
        "session_id": session["id"], "club_id": "iron-7", "calibration_id": calibrated["id"],
        "timing_mode": "native",
    }
    invalid = {"file": ("capture.mp4", b"Fichier de test corrompu", "video/mp4")}
    assert api.post("/api/shots", data=fields, files=invalid).status_code == 422
    unconfirmed_export = api.post(
        "/api/shots", data={**fields, "timing_mode": "capture_fps", "capture_fps": "240"}, files=invalid,
    )
    assert unconfirmed_export.status_code == 422 and "export uniforme" in unconfirmed_export.json()["detail"]
    fields["timing_attested"] = "true"
    tagged = Path(dataset["file"])
    refused = api.post(
        "/api/shots", data=fields, files={"file": (tagged.name, tagged.read_bytes(), "video/mp4")},
    )
    assert refused.status_code == 422 and "synthétique" in refused.json()["detail"]
    synthetic_session = api.post("/api/sessions", json={"name": "Validation", "origin": "SYNTHETIC"}).json()
    mismatched = api.post(
        "/api/shots", data={**fields, "session_id": synthetic_session["id"]}, files=invalid,
    )
    assert mismatched.status_code == 422 and "même origine" in mismatched.json()["detail"]
    assert api.post(
        "/api/shots", data=fields, files={"file": ("capture.html", b"contenu", "text/html")},
    ).status_code == 422
    uploaded = api.post("/api/shots", data=fields, files=invalid)
    assert uploaded.status_code == 202, uploaded.text
    shot = _finished(api, uploaded.json()["id"])
    assert shot["status"] == "failed"
    assert shot["error"]
    assert shot["vision"] is None
    assert not shot["simulations"]


def test_synthetic_session_adjustments_and_exports(api, video_tools):
    accepted = api.post("/api/demo")
    assert accepted.status_code == 202
    shot = _finished(api, accepted.json()["id"])
    assert shot["status"] == "completed", shot["error"]
    assert shot["origin"] == "SYNTHETIC"
    assert shot["vision"]["status"] == "ok", shot["vision"]["reason"]
    assert shot["vision"]["metadata"]["timing_source"] == "synthetic_manifest"
    assert shot["synthetic_truth"]["has_shot"]
    assert shot["metrics"]["speed_m_s"]["status"] == "ESTIMATED"
    assert shot["metrics"]["carry_m"]["status"] == "SIMULATED"
    assert shot["metrics"]["point_count"]["status"] == "MEASURED"
    assert shot["metrics"]["backspin_rpm"]["status"] == "ESTIMATED"
    assert shot["metrics"]["backspin_rpm"]["value"] == shot["simulations"]["medium"]["launch"]["spin_rpm"]
    assert set(shot["simulations"]) == {"low", "medium", "high"}
    assert len(shot["simulations"]["medium"]["points"]) > 10
    assert len(api.get("/api/shots?origin=SYNTHETIC").json()) == 1
    assert api.get("/api/shots?origin=REAL").json() == []
    created = datetime.fromisoformat(shot["created_at"])
    local = created.astimezone(timezone(timedelta(hours=2)))
    assert len(api.get("/api/shots", params={"from_at": local.isoformat()}).json()) == 1
    assert api.get("/api/shots", params={"before_at": local.isoformat()}).json() == []

    shot_path = f"/api/shots/{shot['id']}"
    media = api.get(f"{shot_path}/media", headers={"Range": "bytes=0-31"})
    assert media.status_code == 206 and media.headers["content-type"] == "video/mp4"
    assert media.content[4:8] == b"ftyp"
    observation = next(frame for frame in shot["vision"]["frames"] if frame["accepted"])
    index = observation["index"]
    png = api.get(f"{shot_path}/frames/{index}")
    assert png.status_code == 200 and png.content.startswith(b"\x89PNG\r\n\x1a\n")
    original = api.get(f"{shot_path}/revisions/0").json()
    x, y = observation["point_px"]
    correction = {
        "revision": 0, "frame_index": index, "x_px": x + 0.1, "y_px": y,
        "reason": "Correction contrôlée sur une séquence synthétique",
    }
    edited = api.post(f"{shot_path}/corrections", json=correction)
    assert edited.status_code == 200, edited.text
    assert edited.json()["revision"] == 1
    assert edited.json()["corrections"][0]["before_point_px"] == [x, y]
    assert edited.json()["vision"]["quality"]["manual_corrections"] == 1
    assert api.get(f"{shot_path}/revisions/0").json() == original
    assert api.post(f"{shot_path}/corrections", json=correction).status_code == 409

    simulated = api.post(f"{shot_path}/simulate", json={"revision": 1, "wind_z_m_s": 3.5})
    assert simulated.status_code == 200, simulated.text
    assert simulated.json()["revision"] == 2
    assert simulated.json()["simulation_settings"]["wind_z_m_s"] == 3.5
    assert simulated.json()["vision"] == edited.json()["vision"]
    assert simulated.json()["metrics"]["lateral_m"]["value"] > 0
    export = api.get("/api/export?format=json").json()
    assert export["real"] == []
    assert export["synthetic"][0]["revision"] == 2
    history = api.get("/api/export?format=csv&origin=SYNTHETIC")
    rows = list(csv.DictReader(io.StringIO(history.content.decode("utf-8-sig"))))
    assert any(row["origin"] == "SYNTHETIC" and row["metric_status"] == "SIMULATED" for row in rows)
    diagnostic = api.get(f"{shot_path}/export?format=json").json()
    assert diagnostic["vision"]["frames"][index]["pts_s"] == observation["pts_s"]
    assert diagnostic["corrections"] == edited.json()["corrections"]


def test_progressive_slow_clip_keeps_original_and_applies_saved_plane(api, tmp_path, video_tools):
    fixture = generate_dataset(tmp_path / "reference", fps=120, export_fps=30, reference_markers=True)
    session = api.post("/api/sessions", json={"name": "Validation progressive", "origin": "SYNTHETIC"}).json()
    source = Path(fixture["file"])
    files = {"file": (source.name, source.read_bytes(), "video/mp4")}
    fields = {"session_id": session["id"], "club_id": "iron-7"}
    imported = api.post("/api/shots", data=fields, files=files)
    assert imported.status_code == 202, imported.text
    shot_id = imported.json()["id"]
    preliminary = _finished(api, shot_id)
    assert preliminary["status"] == "completed", preliminary["error"]
    assert preliminary["calibration_id"] is None and preliminary["timing_mode"] == "auto"
    assert preliminary["vision"]["status"] == "ok", preliminary["vision"]["reason"]
    assert preliminary["media_metadata"]["presentation_fps"] == pytest.approx(30)
    assert preliminary["metrics"]["observed_distance_px"]["value"] > 100
    assert preliminary["metrics"]["speed_m_s"]["status"] == "UNAVAILABLE"
    assert preliminary["metrics"]["speed_m_s"]["value"] is None and preliminary["simulations"] == {}
    shot_url = f"/api/shots/{shot_id}"
    original_response = api.get(f"{shot_url}/revisions/0").json()

    reference = api.post(f"{shot_url}/calibrations/plane", json={
        "name": "Rectangle mesuré", "frame_index": 0, "target_right": True, "attests_plane": True,
        **fixture["reference_plane"],
    })
    assert reference.status_code == 201, reference.text
    calibration = reference.json()
    assert calibration["origin"] == "SYNTHETIC" and calibration["method"] == "reference_plane"
    assert calibration["pose_rmse_px"] is None
    assert api.get(f"/api/calibrations/{calibration['id']}/pose").content[:8] == b"\x89PNG\r\n\x1a\n"
    selection = {"revision": 0, "calibration_id": calibration["id"]}
    rejected = api.post(f"{shot_url}/measure", json={**selection, "timing_mode": "native", "timing_attested": True})
    assert rejected.status_code == 422 and "ralenti" in rejected.json()["detail"]
    pending = api.post(f"{shot_url}/measure", json=selection).json()
    assert pending["revision"] == 1 and pending["vision"]["frames"] == preliminary["vision"]["frames"]
    assert pending["simulations"] == {}
    timing = {"timing_mode": "capture_fps", "timing_attested": True, "capture_fps": 120}
    measured = api.post(f"{shot_url}/measure", json={**selection, **timing, "revision": 1})
    assert measured.status_code == 200, measured.text
    result = measured.json()
    assert result["vision"]["launch"] is not None, result["vision"]["measurement_issues"]
    assert result["revision"] == 2 and result["vision"]["tracking_revision"] == 2
    assert result["vision"]["observed"] and result["vision"]["quality"]["indicator"] == "limited"
    assert result["metrics"]["speed_m_s"]["value"] == pytest.approx(43.0, rel=0.07)
    assert result["vision"]["metadata"]["physical_fps"] == pytest.approx(120)
    assert result["metrics"]["carry_m"]["status"] == "SIMULATED"

    index = next(frame["index"] for frame in result["vision"]["frames"] if frame["accepted"])
    x, y = result["vision"]["frames"][index]["point_px"]
    correction = api.post(f"{shot_url}/corrections", json={
        "revision": 2, "frame_index": index, "x_px": x + 0.1, "y_px": y, "reason": "Contrôle du centre",
    })
    assert correction.status_code == 200, correction.text
    assert correction.json()["vision"]["quality"]["manual_corrections"] == 1
    assert api.get(f"{shot_url}/revisions/0").json() == original_response
    assert api.post(f"{shot_url}/measure", json={**selection, **timing, "revision": 1}).status_code == 409

    reused = api.post("/api/shots", data={**fields, **timing, "calibration_id": calibration["id"]}, files=files)
    assert reused.status_code == 202, reused.text
    second = _finished(api, reused.json()["id"])
    assert second["vision"]["launch"] is not None and second["calibration_id"] == calibration["id"]
    assert len(api.get("/api/shots?origin=SYNTHETIC").json()) == 2


def test_cancel_background_work(api, monkeypatch):
    entered = Event()
    cancelled = Event()

    def blocked_generation(_jobs, _shot, _source, event):
        entered.set()
        if not event.wait(10):
            pytest.fail("Le travail en cours n’a pas reçu le signal d’annulation.")
        cancelled.set()
        raise AnalysisCancelled("Analyse annulée.")

    monkeypatch.setattr(AnalysisJobs, "_prepare_demo", blocked_generation)
    submitted = api.post("/api/demo")
    assert submitted.status_code == 202 and entered.wait(5)
    shot_id = submitted.json()["id"]
    response = api.post(f"/api/shots/{shot_id}/cancel")
    assert response.status_code == 200 and response.json()["status"] == "cancelled"
    assert cancelled.wait(5)
    assert _finished(api, shot_id)["vision"] is None


def test_automatic_practice_for_multiple_clubs_and_origins(api, tmp_path, video_tools):
    fixture = generate_dataset(tmp_path / "practice", capture_tag=True)
    source = Path(fixture["file"])
    files = {"file": ("ma-frappe.mp4", source.read_bytes(), "video/mp4")}
    assert api.post("/api/shots", data={"club_id": "absent"}, files=files).status_code == 404
    assert api.get("/api/sessions").json() == []
    successful = []
    for club in ("iron-7", "driver"):
        response = api.post("/api/shots", data={"club_id": club}, files=files)
        assert response.status_code == 202, response.text
        shot = _finished(api, response.json()["id"])
        assert shot["status"] == "completed", shot["error"]
        assert shot["origin"] == "SYNTHETIC" and shot["calibration_id"] is None
        assert not shot["timing_attested"] and shot["timing_mode"] == "auto"
        assert shot["vision"]["metadata"]["physical_fps"] is None
        assert shot["vision"]["frames"][12]["t_s"] is None
        assert shot["vision"]["frames"][12]["estimated_t_s"] == pytest.approx(12 / 240)
        metrics = shot["metrics"]
        assert metrics["point_count"]["status"] == "MEASURED"
        assert metrics["scale_m_per_px"]["value"] == pytest.approx(0.0036, rel=0.1)
        assert metrics["speed_m_s"]["value"] == pytest.approx(fixture["truth"]["speed_m_s"], rel=0.10)
        assert 0 < metrics["speed_m_s"]["uncertainty"] < 6
        assert metrics["angle_deg"]["value"] == pytest.approx(fixture["truth"]["angle_deg"], abs=3)
        assert metrics["lateral_m"]["value"] is None
        assert metrics["backspin_rpm"]["status"] == "ESTIMATED"
        flight = shot["simulations"]["medium"]
        assert flight["launch"]["speed_m_s"] == metrics["speed_m_s"]["value"]
        assert flight["launch"]["elevation_deg"] == metrics["angle_deg"]["value"]
        assert flight["launch"]["spin_rpm"] == metrics["backspin_rpm"]["value"]
        for key in ("total_m", "carry_m", "flight_time_s", "apex_m"):
            assert metrics[key]["status"] == "SIMULATED"
            assert metrics[key]["value"] == flight[key] > 0
        successful.append(shot)
    first, second = successful
    assert first["session_id"] == second["session_id"]
    assert first["vision"]["launch"] == second["vision"]["launch"]
    assert first["metrics"]["backspin_rpm"]["value"] > second["metrics"]["backspin_rpm"]["value"]
    assert first["metrics"]["carry_m"]["value"] != second["metrics"]["carry_m"]["value"]
    assert api.get("/api/sessions").json()[0]["shot_count"] == 2
    revised = api.post(f"/api/shots/{first['id']}/simulate",
                       json={"revision": 0, "drag_coefficient": 0.3, "lift_scale": 1.4, "spin_rpms": [1000, 2000, 3000]}).json()
    assert revised["simulations"]["medium"]["options"]["drag_coefficient"] == 0.3
    assert revised["simulations"]["medium"]["spin_rpm"] == 2000
    assert revised["metrics"]["backspin_rpm"]["value"] is None
    assert first["vision"] == revised["vision"]
    broken = api.post("/api/shots", data={"club_id": "iron-7"}, files={"file": ("broken.mov", b"unreadable")})
    assert broken.status_code == 202
    failure = _finished(api, broken.json()["id"])
    assert failure["status"] == "failed" and failure["session_id"] != first["session_id"]
    assert failure["origin"] == "REAL" and not failure["simulations"]
    assert len(api.get("/api/export").json()["synthetic"]) == 2
