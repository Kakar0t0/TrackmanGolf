import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

from packages.contracts.metrics import Origin

from .models import ShotFilters

DEFAULT_CLUBS = (
    ("driver", "Driver", "DRIVER"),
    ("wood-3", "Bois 3", "WOOD"),
    ("wood-5", "Bois 5", "WOOD"),
    ("hybrid-4", "Hybride 4", "HYBRID"),
    *((f"iron-{index}", f"Fer {index}", "IRON") for index in range(3, 10)),
    ("wedge-p", "Pitching wedge", "WEDGE"),
    ("putter", "Putter", "PUTTER"),
)

SHOTS_COLUMNS = """
    id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id),
    club_id TEXT NOT NULL REFERENCES clubs(id),
    calibration_id TEXT REFERENCES calibrations(id),
    origin TEXT NOT NULL, filename TEXT NOT NULL, created_at TEXT NOT NULL,
    status TEXT NOT NULL, progress REAL NOT NULL DEFAULT 0, error TEXT,
    revision INTEGER NOT NULL DEFAULT 0, media_name TEXT NOT NULL,
    timing_mode TEXT NOT NULL, capture_fps REAL, timing_attested INTEGER NOT NULL,
    detection_mode TEXT NOT NULL, synthetic_truth TEXT, media_metadata TEXT
"""
SHOT_INDEXES = """
CREATE INDEX IF NOT EXISTS shots_session ON shots (session_id);
CREATE INDEX IF NOT EXISTS shots_source_date ON shots (origin, created_at);
"""
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, origin TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS clubs (
    id TEXT PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
    category TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS calibrations (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, origin TEXT NOT NULL, created_at TEXT NOT NULL,
    camera_notes TEXT NOT NULL, tee_height_mm REAL NOT NULL, camera TEXT, pose_name TEXT
);
CREATE TABLE IF NOT EXISTS shots ({SHOTS_COLUMNS});
CREATE TABLE IF NOT EXISTS shot_revisions (
    shot_id TEXT NOT NULL REFERENCES shots(id), revision INTEGER NOT NULL, created_at TEXT NOT NULL,
    vision TEXT NOT NULL, metrics TEXT NOT NULL, simulations TEXT NOT NULL,
    simulation_settings TEXT NOT NULL, correction TEXT,
    PRIMARY KEY (shot_id, revision)
);
{SHOT_INDEXES}
"""

SUMMARY_COLUMNS = """
s.id, s.session_id, s.club_id, s.calibration_id, s.origin, s.filename, s.created_at,
s.status, s.progress, s.error, s.revision, r.metrics
"""
DETAIL_COLUMNS = """
s.timing_mode, s.capture_fps, s.timing_attested, s.detection_mode, s.synthetic_truth, s.media_metadata,
r.vision, r.simulations, r.simulation_settings
"""
SHOT_FROM = """
FROM shots s LEFT JOIN shot_revisions r ON r.shot_id = s.id AND r.revision = s.revision
"""


class StoreError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def unpack(row: sqlite3.Row, *keys: str) -> dict:
    record = dict(row)
    for key in keys:
        if record[key] is not None:
            record[key] = json.loads(record[key])
    return record


class Store:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.path = self.root / "golf.sqlite3"

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    @contextmanager
    def write(self):
        with closing(self.connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            yield connection

    def initialize(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "calibrations").mkdir(exist_ok=True)
        (self.root / "shots").mkdir(exist_ok=True)
        with closing(self.connect()) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(SCHEMA)
            self._migrate_shots(connection)
        with self.write() as connection:
            connection.executemany(
                "INSERT OR IGNORE INTO clubs VALUES (?, ?, ?, ?)",
                ((*club, now()) for club in DEFAULT_CLUBS),
            )
            connection.execute(
                "UPDATE shots SET status='failed', error=? WHERE status IN ('queued', 'running')",
                ("Analyse interrompue au redémarrage. Importez à nouveau la séquence.",),
            )

    @staticmethod
    def _migrate_shots(connection: sqlite3.Connection) -> None:
        # Rebuild the parent table without renaming it first, so revision foreign keys keep their target.
        connection.execute("PRAGMA foreign_keys=OFF")
        try:
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                columns = {row["name"]: row for row in connection.execute("PRAGMA table_info(shots)")}
                if "media_metadata" in columns and not columns["calibration_id"]["notnull"]:
                    return
                legacy = """id, session_id, club_id, calibration_id, origin, filename, created_at, status,
                            progress, error, revision, media_name, timing_mode, capture_fps, timing_attested,
                            detection_mode, synthetic_truth"""
                if "media_metadata" in columns:
                    legacy += ", media_metadata"
                connection.execute(f"CREATE TABLE shots_new ({SHOTS_COLUMNS})")
                connection.execute(f"INSERT INTO shots_new ({legacy}) SELECT {legacy} FROM shots")
                connection.execute("DROP TABLE shots")
                connection.execute("ALTER TABLE shots_new RENAME TO shots")
                for index in SHOT_INDEXES.strip().splitlines():
                    connection.execute(index)
                if connection.execute("PRAGMA foreign_key_check").fetchone():
                    raise StoreError(500, "Impossible de conserver les liens de l’historique pendant la migration.")
        finally:
            connection.execute("PRAGMA foreign_keys=ON")

    def sessions(self) -> list[dict]:
        with closing(self.connect()) as connection:
            rows = connection.execute(
                """SELECT se.*, count(sh.id) AS shot_count FROM sessions se
                LEFT JOIN shots sh ON sh.session_id=se.id
                GROUP BY se.id ORDER BY se.created_at DESC, se.id DESC"""
            )
            return [dict(row) for row in rows]

    def add_session(self, name: str, origin: Origin = "REAL") -> dict:
        session = dict(id=str(uuid4()), name=name, origin=origin, created_at=now())
        with self.write() as connection:
            connection.execute(
                "INSERT INTO sessions VALUES (:id, :name, :origin, :created_at)", session
            )
        return {**session, "shot_count": 0}

    def clubs(self) -> list[dict]:
        with closing(self.connect()) as connection:
            clubs = [dict(row) for row in connection.execute("SELECT * FROM clubs ORDER BY rowid")]
        order = {club[0]: index for index, club in enumerate(DEFAULT_CLUBS)}
        return sorted(clubs, key=lambda club: order.get(club["id"], len(order)))

    def club(self, club_id: str) -> dict:
        with closing(self.connect()) as connection:
            row = connection.execute("SELECT * FROM clubs WHERE id=?", (club_id,)).fetchone()
        if row is None:
            raise StoreError(404, "Club introuvable. Choisissez un club de votre sac.")
        return dict(row)

    def add_club(self, name: str, category: str) -> dict:
        club = dict(id=str(uuid4()), name=name, category=category, created_at=now())
        try:
            with self.write() as connection:
                connection.execute(
                    "INSERT INTO clubs VALUES (:id, :name, :category, :created_at)", club
                )
        except sqlite3.IntegrityError as exc:
            raise StoreError(409, "Un club porte déjà ce nom.") from exc
        return club

    def add_calibration(self, item: dict) -> None:
        with self.write() as connection:
            connection.execute(
                """INSERT INTO calibrations
                VALUES (:id, :name, :origin, :created_at, :camera_notes, :tee_height_mm, :camera, :pose_name)""",
                {**item, "camera": dump(item["camera"])},
            )

    def complete_demo_calibration(self, calibration_id: str, camera: dict, pose_name: str) -> None:
        with self.write() as connection:
            connection.execute(
                "UPDATE calibrations SET camera=?, pose_name=? WHERE id=?",
                (dump(camera), pose_name, calibration_id),
            )

    def calibrations(self) -> list[dict]:
        with closing(self.connect()) as connection:
            rows = connection.execute(
                "SELECT * FROM calibrations WHERE camera IS NOT NULL ORDER BY created_at DESC"
            )
            return [unpack(row, "camera") for row in rows]

    def calibration(self, calibration_id: str) -> dict:
        with closing(self.connect()) as connection:
            row = connection.execute(
                "SELECT * FROM calibrations WHERE id=? AND camera IS NOT NULL", (calibration_id,)
            ).fetchone()
        if row is None:
            raise StoreError(404, "Calibration introuvable.")
        return unpack(row, "camera")

    def capture_origin(self, session_id: str, club_id: str, calibration_id: str | None) -> Origin:
        with closing(self.connect()) as connection:
            session = connection.execute("SELECT origin FROM sessions WHERE id=?", (session_id,)).fetchone()
            club = connection.execute("SELECT id FROM clubs WHERE id=?", (club_id,)).fetchone()
        if session is None or club is None:
            raise StoreError(404, "Session ou club introuvable.")
        if calibration_id is not None:
            calibration = self.calibration(calibration_id)
            if session["origin"] != calibration["origin"]:
                raise StoreError(422, "La session et la calibration doivent avoir la même origine.")
        return session["origin"]

    def enqueue(self, shot: dict, demo: bool = False) -> dict:
        with self.write() as connection:
            active = connection.execute(
                "SELECT count(*) FROM shots WHERE status IN ('queued', 'running')"
            ).fetchone()[0]
            if active >= 8:
                raise StoreError(429, "La file d’analyse est pleine. Attendez la fin d’une analyse.")
            if shot["session_id"] is None:
                # Group consecutive imports by local calendar day without reusing an expert session.
                day = datetime.fromisoformat(shot["created_at"]).astimezone().date()
                origin = shot["origin"]
                shot["session_id"] = str(uuid5(NAMESPACE_URL, f"ligne-de-jeu/practice/{origin}/{day}"))
                label = "Practice" if origin == "REAL" else "Validation synthétique"
                connection.execute(
                    "INSERT INTO sessions VALUES (?, ?, ?, ?) ON CONFLICT(id) DO NOTHING",
                    (shot["session_id"], f"{label} du {day:%d/%m/%Y}", origin, shot["created_at"]),
                )
            if demo:
                connection.execute(
                    "INSERT INTO sessions VALUES (?, ?, 'SYNTHETIC', ?)",
                    (shot["session_id"], "Essai synthétique", shot["created_at"]),
                )
                connection.execute(
                    "INSERT INTO calibrations VALUES (?, ?, 'SYNTHETIC', ?, ?, 0, NULL, NULL)",
                    (
                        shot["calibration_id"], "Montage synthétique", shot["created_at"],
                        "Géométrie du générateur de validation",
                    ),
                )
            connection.execute(
                """INSERT INTO shots (id, session_id, club_id, calibration_id, origin, filename,
                created_at, status, media_name, timing_mode, capture_fps, timing_attested, detection_mode)
                VALUES (:id, :session_id, :club_id, :calibration_id, :origin, :filename,
                :created_at, 'queued', :media_name, :timing_mode, :capture_fps, :timing_attested, :detection_mode)""",
                shot,
            )
        return self.shot(shot["id"], detail=False)

    def shots(self, filters: ShotFilters, limit: int | None = None, offset: int = 0) -> list[dict]:
        conditions = []
        values = []
        for column, value in (
            ("s.session_id", filters.session_id),
            ("s.club_id", filters.club_id),
            ("s.origin", filters.origin),
        ):
            if value is not None:
                conditions.append(f"{column}=?")
                values.append(str(value))
        if filters.from_date:
            conditions.append("substr(s.created_at, 1, 10) >= ?")
            values.append(filters.from_date.isoformat())
        if filters.to_date:
            conditions.append("substr(s.created_at, 1, 10) <= ?")
            values.append(filters.to_date.isoformat())
        if filters.from_at:
            conditions.append("s.created_at >= ?")
            values.append(filters.from_at.astimezone(timezone.utc).isoformat(timespec="milliseconds"))
        if filters.before_at:
            conditions.append("s.created_at < ?")
            values.append(filters.before_at.astimezone(timezone.utc).isoformat(timespec="milliseconds"))
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        paging = ""
        if limit is not None:
            paging = " LIMIT ? OFFSET ?"
            values.extend((limit, offset))
        with closing(self.connect()) as connection:
            rows = connection.execute(
                f"SELECT {SUMMARY_COLUMNS} {SHOT_FROM} {where} ORDER BY s.created_at DESC, s.id DESC{paging}",
                values,
            )
            return [self.serialize_shot(row) for row in rows]

    @staticmethod
    def serialize_shot(row: sqlite3.Row) -> dict:
        decoded = [
            key for key in ("metrics", "synthetic_truth", "media_metadata", "vision", "simulations", "simulation_settings")
            if key in row.keys()
        ]
        record = unpack(row, *decoded)
        record["metrics"] = record["metrics"] or {}
        if "vision" in record:
            record["simulations"] = record["simulations"] or {}
            record["timing_attested"] = bool(record["timing_attested"])
        return record

    def shot(self, shot_id: str, detail: bool = True) -> dict:
        with closing(self.connect()) as connection:
            columns = f"{SUMMARY_COLUMNS}, {DETAIL_COLUMNS}" if detail else SUMMARY_COLUMNS
            row = connection.execute(
                f"SELECT {columns} {SHOT_FROM} WHERE s.id=?", (shot_id,)
            ).fetchone()
            if row is None:
                raise StoreError(404, "Frappe introuvable.")
            result = self.serialize_shot(row)
            if detail:
                actions = connection.execute(
                    """SELECT correction FROM shot_revisions
                    WHERE shot_id=? AND revision<=? AND correction IS NOT NULL ORDER BY revision""",
                    (shot_id, row["revision"]),
                )
                result["corrections"] = [json.loads(action["correction"]) for action in actions]
        return result

    def media_path(self, shot_id: str) -> Path:
        with closing(self.connect()) as connection:
            row = connection.execute("SELECT media_name FROM shots WHERE id=?", (shot_id,)).fetchone()
        if row is None:
            raise StoreError(404, "Frappe introuvable.")
        return self.root / "shots" / shot_id / row["media_name"]

    def start(self, shot_id: str) -> bool:
        with self.write() as connection:
            cursor = connection.execute(
                "UPDATE shots SET status='running' WHERE id=? AND status='queued'", (shot_id,)
            )
            return cursor.rowcount == 1

    def progress(self, shot_id: str, fraction: float) -> None:
        with self.write() as connection:
            connection.execute(
                "UPDATE shots SET progress=max(progress, ?) WHERE id=? AND status='running'",
                (min(0.99, fraction), shot_id),
            )

    def record_inspection(self, shot_id: str, metadata: dict) -> None:
        with self.write() as connection:
            connection.execute(
                "UPDATE shots SET media_metadata=?, progress=max(progress, 0.15) WHERE id=? AND status='running'",
                (dump(metadata), shot_id),
            )

    def cancel(self, shot_id: str) -> dict:
        with self.write() as connection:
            cursor = connection.execute(
                "UPDATE shots SET status='cancelled' WHERE id=? AND status IN ('queued', 'running')",
                (shot_id,),
            )
        shot = self.shot(shot_id, detail=False)
        if cursor.rowcount != 1 and shot["status"] != "cancelled":
            raise StoreError(409, "L’analyse de cette frappe est déjà terminée.")
        return shot

    def fail(self, shot_id: str, message: str) -> None:
        with self.write() as connection:
            connection.execute(
                "UPDATE shots SET status='failed', error=? WHERE id=? AND status IN ('queued', 'running')",
                (message, shot_id),
            )

    @staticmethod
    def _insert_revision(
        connection: sqlite3.Connection, shot_id: str, revision: int, result: dict, correction: dict | None
    ) -> None:
        connection.execute(
            "INSERT INTO shot_revisions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                shot_id, revision, now(), dump(result["vision"]), dump(result["metrics"]),
                dump(result["simulations"]), dump(result["simulation_settings"]),
                dump(correction) if correction is not None else None,
            ),
        )

    def finish(self, shot_id: str, result: dict, truth: dict | None = None) -> None:
        with self.write() as connection:
            cursor = connection.execute(
                """UPDATE shots SET status='completed', progress=1, synthetic_truth=?
                WHERE id=? AND status='running'""",
                (dump(truth) if truth is not None else None, shot_id),
            )
            if cursor.rowcount == 1:
                self._insert_revision(connection, shot_id, 0, result, None)

    def revise(self, shot_id: str, previous: int, result: dict, correction: dict | None = None, *,
               processing: dict | None = None) -> dict:
        with self.write() as connection:
            cursor = connection.execute(
                "UPDATE shots SET revision=revision+1 WHERE id=? AND revision=? AND status='completed'",
                (shot_id, previous),
            )
            if cursor.rowcount != 1:
                raise StoreError(409, "La frappe a changé. Rechargez son résultat avant de modifier.")
            if processing is not None:
                connection.execute(
                    """UPDATE shots SET calibration_id=:calibration_id, timing_mode=:timing_mode,
                    capture_fps=:capture_fps, timing_attested=:timing_attested WHERE id=:id""",
                    {**processing, "id": shot_id},
                )
            self._insert_revision(connection, shot_id, previous + 1, result, correction)
        return self.shot(shot_id)

    def revisions(self, shot_id: str) -> list[dict]:
        self.shot(shot_id, detail=False)
        with closing(self.connect()) as connection:
            rows = connection.execute(
                """SELECT revision, created_at, correction FROM shot_revisions
                WHERE shot_id=? ORDER BY revision""",
                (shot_id,),
            )
            return [unpack(row, "correction") for row in rows]

    def revision(self, shot_id: str, revision: int) -> dict:
        with closing(self.connect()) as connection:
            row = connection.execute(
                "SELECT * FROM shot_revisions WHERE shot_id=? AND revision=?", (shot_id, revision)
            ).fetchone()
        if row is None:
            raise StoreError(404, "Révision introuvable.")
        return unpack(row, "vision", "metrics", "simulations", "simulation_settings", "correction")
