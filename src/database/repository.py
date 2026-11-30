"""SQLite persistence layer for SkyGuard AI."""

from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3
from typing import Iterator, Protocol, Sequence

from src.config import get_config
from src.database.models import (
    FrameDescriptionRecord,
    FrameRecord,
    FrameWithDetections,
    MonitoringSession,
    ObjectDetection,
)
from src.database.schema import INDEX_STATEMENTS, SCHEMA_STATEMENTS
from src.telemetry.models import TelemetryRecord


class DatabaseRepository(Protocol):
    """Interface for managing SQLite schema and data access."""

    def initialize(self, db_path: Path | None = None) -> None:
        """Create database tables and indexes if they do not exist."""
        ...

    def health_check(self) -> bool:
        """Verify database connectivity."""
        ...


class SQLiteRepository:
    """SQLite-backed repository for sessions, frames, and object detections."""

    def __init__(self, db_path: Path | None = None) -> None:
        """Bind the repository to a SQLite database path from config or argument."""
        self.db_path: Path = Path(db_path) if db_path is not None else get_config().sqlite_db_path

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Open a SQLite connection with foreign keys enabled and close it on exit."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            yield conn

    def initialize(self, db_path: Path | None = None) -> None:
        """Create all tables and indexes if they do not already exist."""
        if db_path is not None:
            self.db_path = Path(db_path)
        with self.connect() as conn:
            with conn:
                for stmt in SCHEMA_STATEMENTS:
                    conn.execute(stmt)
                self._ensure_backward_compatible_columns(conn)
                for idx_stmt in INDEX_STATEMENTS:
                    conn.execute(idx_stmt)

    def health_check(self) -> bool:
        """Verify database connectivity and core tables."""
        try:
            with self.connect() as conn:
                row = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM sqlite_master WHERE type = 'table' AND name = 'frames';"
                ).fetchone()
                return bool(row and row["cnt"] == 1)
        except sqlite3.Error:
            return False

    # ------------------------------------------------------------------
    # Monitoring Sessions
    # ------------------------------------------------------------------

    def create_session(self, session: MonitoringSession) -> MonitoringSession:
        """Insert a new monitoring session."""
        with self.connect() as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO monitoring_sessions (
                        session_id, drone_id, name, source_type, status,
                        started_at, ended_at, is_simulated, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        session.session_id,
                        session.drone_id,
                        session.name,
                        session.source_type,
                        session.status,
                        session.started_at,
                        session.ended_at,
                        1 if session.is_simulated else 0,
                        session.created_at,
                    ),
                )
        return session

    def get_session(self, session_id: str) -> MonitoringSession | None:
        """Retrieve a monitoring session by ID, or None if not found."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM monitoring_sessions WHERE session_id = ?;",
                (session_id,),
            ).fetchone()
        return self._row_to_session(row) if row is not None else None

    def list_sessions(self) -> list[MonitoringSession]:
        """Return all monitoring sessions ordered by start time descending."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM monitoring_sessions ORDER BY started_at DESC, session_id ASC;"
            ).fetchall()
        return [self._row_to_session(r) for r in rows]

    # ------------------------------------------------------------------
    # Frames & Detections
    # ------------------------------------------------------------------

    def insert_frame(self, frame: FrameRecord) -> FrameRecord:
        """Insert a single frame record."""
        with self.connect() as conn:
            with conn:
                self._insert_frame_row(conn, frame)
        return frame

    def insert_detections(
        self, frame_id: str, detections: Sequence[ObjectDetection]
    ) -> list[ObjectDetection]:
        """Insert multiple detections for a frame within a single transaction."""
        validated: list[ObjectDetection] = []
        for det in detections:
            if det.frame_id != frame_id:
                raise ValueError(
                    f"Detection {det.detection_id!r} frame_id {det.frame_id!r} "
                    f"does not match target frame_id {frame_id!r}."
                )
            validated.append(det)

        if not validated:
            return []

        with self.connect() as conn:
            with conn:
                for det in validated:
                    self._insert_detection_row(conn, det)
        return validated

    def update_frame_detection_status(
        self,
        frame_id: str,
        processing_status: str,
        annotated_image_path: str | None = None,
        detection_error: str | None = None,
        scene_description: str | None = None,
    ) -> None:
        """Update detection processing status and optional annotated path/error."""
        with self.connect() as conn:
            with conn:
                if scene_description is not None:
                    conn.execute(
                        """
                        UPDATE frames
                        SET processing_status = ?,
                            annotated_image_path = COALESCE(?, annotated_image_path),
                            detection_error = ?,
                            scene_description = ?
                        WHERE frame_id = ?;
                        """,
                        (
                            processing_status,
                            annotated_image_path,
                            detection_error,
                            scene_description,
                            frame_id,
                        ),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE frames
                        SET processing_status = ?,
                            annotated_image_path = COALESCE(?, annotated_image_path),
                            detection_error = ?
                        WHERE frame_id = ?;
                        """,
                        (
                            processing_status,
                            annotated_image_path,
                            detection_error,
                            frame_id,
                        ),
                    )

    def replace_detections_for_frame(
        self,
        frame_id: str,
        detections: Sequence[ObjectDetection],
        processing_status: str = "completed",
        annotated_image_path: str | None = None,
        detection_error: str | None = None,
        scene_description: str | None = None,
    ) -> list[ObjectDetection]:
        """Atomically replace detections for a frame and update its status."""
        validated: list[ObjectDetection] = []
        for det in detections:
            if det.frame_id != frame_id:
                raise ValueError(
                    f"Detection {det.detection_id!r} frame_id {det.frame_id!r} "
                    f"does not match target frame_id {frame_id!r}."
                )
            validated.append(det)

        with self.connect() as conn:
            with conn:
                conn.execute("DELETE FROM detections WHERE frame_id = ?;", (frame_id,))
                for det in validated:
                    self._insert_detection_row(conn, det)
                if scene_description is not None:
                    conn.execute(
                        """
                        UPDATE frames
                        SET processing_status = ?,
                            annotated_image_path = ?,
                            detection_error = ?,
                            scene_description = ?
                        WHERE frame_id = ?;
                        """,
                        (
                            processing_status,
                            annotated_image_path,
                            detection_error,
                            scene_description,
                            frame_id,
                        ),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE frames
                        SET processing_status = ?,
                            annotated_image_path = ?,
                            detection_error = ?
                        WHERE frame_id = ?;
                        """,
                        (
                            processing_status,
                            annotated_image_path,
                            detection_error,
                            frame_id,
                        ),
                    )
        return validated

    def get_frames_by_status(
        self, session_id: str, statuses: Sequence[str]
    ) -> list[FrameRecord]:
        """Return frames in a session matching any of the given processing statuses."""
        if not statuses:
            return []
        placeholders = ",".join("?" for _ in statuses)
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM frames
                WHERE session_id = ? AND processing_status IN ({placeholders})
                ORDER BY frame_number ASC;
                """,
                [session_id, *statuses],
            ).fetchall()
        return [self._row_to_frame(r) for r in rows]

    def insert_frame_with_detections(
        self, frame: FrameRecord, detections: Sequence[ObjectDetection]
    ) -> FrameWithDetections:
        """Atomically insert a frame and all of its detections in one transaction."""
        for det in detections:
            if det.frame_id != frame.frame_id:
                raise ValueError(
                    f"Detection {det.detection_id!r} frame_id {det.frame_id!r} "
                    f"does not match frame {frame.frame_id!r}."
                )

        with self.connect() as conn:
            with conn:
                self._insert_frame_row(conn, frame)
                for det in detections:
                    self._insert_detection_row(conn, det)

        return FrameWithDetections(frame=frame, detections=list(detections))

    def get_frame_by_id(self, frame_id: str) -> FrameRecord | None:
        """Retrieve a single frame by its ID."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM frames WHERE frame_id = ?;",
                (frame_id,),
            ).fetchone()
        return self._row_to_frame(row) if row is not None else None

    def get_frames_by_session(
        self, session_id: str, limit: int = 100, offset: int = 0
    ) -> list[FrameRecord]:
        """Retrieve frames belonging to a monitoring session ordered by frame number."""
        safe_limit = max(1, min(limit, 500))
        safe_offset = max(0, offset)
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM frames
                WHERE session_id = ?
                ORDER BY frame_number ASC, timestamp ASC
                LIMIT ? OFFSET ?;
                """,
                (session_id, safe_limit, safe_offset),
            ).fetchall()
        return [self._row_to_frame(r) for r in rows]

    def get_detections_by_frame(self, frame_id: str) -> list[ObjectDetection]:
        """Retrieve all detections for a given frame ordered by confidence descending."""
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM detections
                WHERE frame_id = ?
                ORDER BY confidence DESC, detection_id ASC;
                """,
                (frame_id,),
            ).fetchall()
        return [self._row_to_detection(r) for r in rows]

    def get_tracked_detections_by_session(
        self, session_id: str, track_id: int | None = None
    ) -> list[tuple[FrameRecord, ObjectDetection]]:
        """Return `(frame, detection)` pairs with non-null `track_id` ordered by frame sequence."""
        clauses = ["f.session_id = ?", "d.track_id IS NOT NULL"]
        params: list[Any] = [session_id]
        if track_id is not None:
            clauses.append("d.track_id = ?")
            params.append(int(track_id))

        where_sql = " AND ".join(clauses)
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT
                    f.frame_id AS f_frame_id,
                    f.session_id AS f_session_id,
                    f.frame_number AS f_frame_number,
                    f.timestamp AS f_timestamp,
                    f.image_path AS f_image_path,
                    f.drone_id AS f_drone_id,
                    f.latitude AS f_latitude,
                    f.longitude AS f_longitude,
                    f.altitude AS f_altitude,
                    f.zone AS f_zone,
                    f.scene_description AS f_scene_description,
                    f.processing_status AS f_processing_status,
                    f.annotated_image_path AS f_annotated_image_path,
                    f.detection_error AS f_detection_error,
                    f.created_at AS f_created_at,
                    d.detection_id AS d_detection_id,
                    d.frame_id AS d_frame_id,
                    d.object_label AS d_object_label,
                    d.confidence AS d_confidence,
                    d.bbox_json AS d_bbox_json,
                    d.attributes_json AS d_attributes_json,
                    d.model_name AS d_model_name,
                    d.class_id AS d_class_id,
                    d.track_id AS d_track_id,
                    d.detected_at AS d_detected_at,
                    d.created_at AS d_created_at
                FROM detections d
                INNER JOIN frames f ON f.frame_id = d.frame_id
                WHERE {where_sql}
                ORDER BY f.frame_number ASC, d.track_id ASC;
                """,
                params,
            ).fetchall()

        results: list[tuple[FrameRecord, ObjectDetection]] = []
        for row in rows:
            frame = FrameRecord(
                frame_id=str(row["f_frame_id"]),
                session_id=str(row["f_session_id"]),
                frame_number=int(row["f_frame_number"]),
                timestamp=str(row["f_timestamp"]),
                image_path=str(row["f_image_path"]) if row["f_image_path"] is not None else None,
                drone_id=str(row["f_drone_id"]),
                latitude=float(row["f_latitude"]),
                longitude=float(row["f_longitude"]),
                altitude=float(row["f_altitude"]),
                zone=str(row["f_zone"]),
                scene_description=str(row["f_scene_description"]),
                processing_status=str(row["f_processing_status"]),
                annotated_image_path=(
                    str(row["f_annotated_image_path"])
                    if row["f_annotated_image_path"] is not None
                    else None
                ),
                detection_error=(
                    str(row["f_detection_error"])
                    if row["f_detection_error"] is not None
                    else None
                ),
                created_at=str(row["f_created_at"]),
            )
            raw_bbox = json.loads(row["d_bbox_json"]) if row["d_bbox_json"] is not None else None
            bbox = (
                (float(raw_bbox[0]), float(raw_bbox[1]), float(raw_bbox[2]), float(raw_bbox[3]))
                if raw_bbox is not None
                else None
            )
            det = ObjectDetection(
                detection_id=str(row["d_detection_id"]),
                frame_id=str(row["d_frame_id"]),
                object_label=str(row["d_object_label"]),
                confidence=float(row["d_confidence"]),
                bbox=bbox,
                attributes=json.loads(row["d_attributes_json"]) if row["d_attributes_json"] else {},
                model_name=str(row["d_model_name"]) if row["d_model_name"] is not None else None,
                class_id=int(row["d_class_id"]) if row["d_class_id"] is not None else None,
                track_id=int(row["d_track_id"]) if row["d_track_id"] is not None else None,
                detected_at=str(row["d_detected_at"]) if row["d_detected_at"] is not None else None,
                created_at=str(row["d_created_at"]),
            )
            results.append((frame, det))
        return results

    def get_frame_with_detections(self, frame_id: str) -> FrameWithDetections | None:
        """Retrieve a frame together with its detections and any linked event types."""
        with self.connect() as conn:
            frame_row = conn.execute(
                "SELECT * FROM frames WHERE frame_id = ?;",
                (frame_id,),
            ).fetchone()
            if frame_row is None:
                return None
            det_rows = conn.execute(
                """
                SELECT * FROM detections
                WHERE frame_id = ?
                ORDER BY confidence DESC, detection_id ASC;
                """,
                (frame_id,),
            ).fetchall()
            evt_rows = conn.execute(
                "SELECT DISTINCT event_type FROM security_events WHERE frame_id = ? ORDER BY event_type;",
                (frame_id,),
            ).fetchall()

        return FrameWithDetections(
            frame=self._row_to_frame(frame_row),
            detections=[self._row_to_detection(r) for r in det_rows],
            event_types=[str(r["event_type"]) for r in evt_rows],
        )

    def list_frames_with_detections(
        self, limit: int = 50, offset: int = 0
    ) -> list[FrameWithDetections]:
        """Retrieve paginated frames along with their detections."""
        safe_limit = max(1, min(limit, 500))
        safe_offset = max(0, offset)
        with self.connect() as conn:
            frame_rows = conn.execute(
                """
                SELECT * FROM frames
                ORDER BY timestamp DESC, frame_number ASC
                LIMIT ? OFFSET ?;
                """,
                (safe_limit, safe_offset),
            ).fetchall()
            if not frame_rows:
                return []

            frame_ids = [str(r["frame_id"]) for r in frame_rows]
            placeholders = ",".join("?" for _ in frame_ids)
            det_rows = conn.execute(
                f"""
                SELECT * FROM detections
                WHERE frame_id IN ({placeholders})
                ORDER BY confidence DESC, detection_id ASC;
                """,
                frame_ids,
            ).fetchall()
            evt_rows = conn.execute(
                f"""
                SELECT DISTINCT frame_id, event_type FROM security_events
                WHERE frame_id IN ({placeholders})
                ORDER BY event_type ASC;
                """,
                frame_ids,
            ).fetchall()

        dets_by_frame: dict[str, list[ObjectDetection]] = {fid: [] for fid in frame_ids}
        for row in det_rows:
            dets_by_frame[str(row["frame_id"])].append(self._row_to_detection(row))

        evts_by_frame: dict[str, list[str]] = {fid: [] for fid in frame_ids}
        for row in evt_rows:
            evts_by_frame[str(row["frame_id"])].append(str(row["event_type"]))

        return [
            FrameWithDetections(
                frame=self._row_to_frame(r),
                detections=dets_by_frame[str(r["frame_id"])],
                event_types=evts_by_frame[str(r["frame_id"])],
            )
            for r in frame_rows
        ]

    def count_frames_and_detections(self) -> tuple[int, int]:
        """Return `(total_frames, total_detections)`."""
        with self.connect() as conn:
            frame_count = conn.execute("SELECT COUNT(*) FROM frames;").fetchone()[0]
            det_count = conn.execute("SELECT COUNT(*) FROM detections;").fetchone()[0]
        return int(frame_count), int(det_count)

    def get_distinct_zones(self) -> list[str]:
        """Return sorted distinct zone names present in the frames table."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT zone FROM frames ORDER BY zone ASC;"
            ).fetchall()
        return [str(r["zone"]) for r in rows]

    def get_distinct_object_labels(self) -> list[str]:
        """Return sorted distinct object labels present in the detections table."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT object_label FROM detections ORDER BY object_label ASC;"
            ).fetchall()
        return [str(r["object_label"]) for r in rows]

    def delete_simulated_data(self) -> int:
        """Safely delete all simulated sessions (cascading to frames and detections)."""
        with self.connect() as conn:
            with conn:
                cursor = conn.execute(
                    "DELETE FROM monitoring_sessions WHERE is_simulated = 1;"
                )
                return int(cursor.rowcount)

    def delete_session(self, session_id: str) -> int:
        """Delete a monitoring session by ID, cascading to frames, telemetry, and detections."""
        with self.connect() as conn:
            with conn:
                cursor = conn.execute(
                    "DELETE FROM monitoring_sessions WHERE session_id = ?;",
                    (session_id,),
                )
                return int(cursor.rowcount)

    def delete_all_analyses(
        self,
        extracted_frames_dir: Path | None = None,
        annotated_frames_dir: Path | None = None,
    ) -> dict[str, int | str]:
        """Delete all analysis sessions, frames, detections, events, and generated files.

        Preserves `facility_zones` and never touches original uploaded video files.
        """
        import shutil

        self.initialize()
        with self.connect() as conn:
            with conn:
                alerts_del = int(conn.execute("DELETE FROM alerts;").rowcount)
                events_del = int(conn.execute("DELETE FROM security_events;").rowcount)
                vlm_del = int(conn.execute("DELETE FROM frame_descriptions;").rowcount)
                dets_del = int(conn.execute("DELETE FROM detections;").rowcount)
                tel_del = int(conn.execute("DELETE FROM telemetry;").rowcount)
                frames_del = int(conn.execute("DELETE FROM frames;").rowcount)
                sessions_del = int(conn.execute("DELETE FROM monitoring_sessions;").rowcount)
            integrity_row = conn.execute("PRAGMA integrity_check;").fetchone()
            integrity = str(integrity_row[0]) if integrity_row is not None else "unknown"

        files_deleted = 0
        for target_dir in (extracted_frames_dir, annotated_frames_dir):
            if target_dir is None or not target_dir.exists():
                continue
            for child in list(target_dir.iterdir()):
                if child.is_file():
                    child.unlink(missing_ok=True)
                    files_deleted += 1
                elif child.is_dir():
                    files_deleted += sum(1 for p in child.rglob("*") if p.is_file())
                    shutil.rmtree(child, ignore_errors=True)

        return {
            "sessions_deleted": sessions_del,
            "frames_deleted": frames_del,
            "detections_deleted": dets_del,
            "events_deleted": events_del,
            "alerts_deleted": alerts_del,
            "vlm_descriptions_deleted": vlm_del,
            "telemetry_deleted": tel_del,
            "files_deleted": files_deleted,
            "integrity_check": integrity,
        }

    # ------------------------------------------------------------------
    # Telemetry Operations (Phase 3+)
    # ------------------------------------------------------------------

    def insert_telemetry(self, record: TelemetryRecord) -> TelemetryRecord:
        """Insert a single telemetry record."""
        with self.connect() as conn:
            with conn:
                self._insert_telemetry_row(conn, record)
        return record

    def insert_frame_and_telemetry(
        self, frame: FrameRecord, telemetry: TelemetryRecord
    ) -> tuple[FrameRecord, TelemetryRecord]:
        """Atomically insert a frame and its associated telemetry in one transaction."""
        if telemetry.frame_id is not None and telemetry.frame_id != frame.frame_id:
            raise ValueError(
                f"Telemetry {telemetry.telemetry_id!r} frame_id {telemetry.frame_id!r} "
                f"does not match frame {frame.frame_id!r}."
            )
        with self.connect() as conn:
            with conn:
                self._insert_frame_row(conn, frame)
                self._insert_telemetry_row(conn, telemetry)
        return frame, telemetry

    def get_telemetry_by_session(self, session_id: str) -> list[TelemetryRecord]:
        """Retrieve all telemetry records for a session ordered by timestamp ascending."""
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM telemetry
                WHERE session_id = ?
                ORDER BY timestamp ASC, telemetry_id ASC;
                """,
                (session_id,),
            ).fetchall()
        return [self._row_to_telemetry(r) for r in rows]

    def get_telemetry_by_frame(self, frame_id: str) -> TelemetryRecord | None:
        """Retrieve the telemetry record associated with a specific frame."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM telemetry WHERE frame_id = ? LIMIT 1;",
                (frame_id,),
            ).fetchone()
        return self._row_to_telemetry(row) if row is not None else None

    def count_telemetry(self) -> int:
        """Return total number of telemetry records."""
        with self.connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM telemetry;").fetchone()[0]
        return int(count)

    # ------------------------------------------------------------------
    # Frame Visual Descriptions (Phase 7)
    # ------------------------------------------------------------------

    def upsert_frame_description(
        self, record: FrameDescriptionRecord
    ) -> FrameDescriptionRecord:
        """Insert or update a VLM visual description without touching detections."""
        with self.connect() as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO frame_descriptions (
                        frame_id, description, model_name, provider,
                        processing_status, error_details,
                        yolo_vlm_disagreement, disagreement_note,
                        scene_category, scene_confidence, scene_features_json,
                        processed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(frame_id) DO UPDATE SET
                        description = excluded.description,
                        model_name = excluded.model_name,
                        provider = excluded.provider,
                        processing_status = excluded.processing_status,
                        error_details = excluded.error_details,
                        yolo_vlm_disagreement = excluded.yolo_vlm_disagreement,
                        disagreement_note = excluded.disagreement_note,
                        scene_category = excluded.scene_category,
                        scene_confidence = excluded.scene_confidence,
                        scene_features_json = excluded.scene_features_json,
                        processed_at = excluded.processed_at;
                    """,
                    (
                        record.frame_id,
                        record.description,
                        record.model_name,
                        record.provider,
                        record.processing_status,
                        record.error_details,
                        1 if record.yolo_vlm_disagreement else 0,
                        record.disagreement_note,
                        record.scene_category,
                        float(record.scene_confidence),
                        json.dumps(record.scene_features, sort_keys=True),
                        record.processed_at,
                    ),
                )
        return record

    def get_frame_description(self, frame_id: str) -> FrameDescriptionRecord | None:
        """Retrieve a stored VLM description for `frame_id`, if any."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM frame_descriptions WHERE frame_id = ?;",
                (frame_id,),
            ).fetchone()
        return self._row_to_description(row) if row is not None else None

    def get_descriptions_for_frames(
        self, frame_ids: Sequence[str]
    ) -> dict[str, FrameDescriptionRecord]:
        """Batch-fetch VLM descriptions keyed by `frame_id`."""
        if not frame_ids:
            return {}
        placeholders = ",".join("?" for _ in frame_ids)
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM frame_descriptions WHERE frame_id IN ({placeholders});",
                list(frame_ids),
            ).fetchall()
        return {str(r["frame_id"]): self._row_to_description(r) for r in rows}

    # ------------------------------------------------------------------
    # Internal Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _ensure_backward_compatible_columns(conn: sqlite3.Connection) -> None:
        """Safely add Phase 3/4 columns to pre-existing SQLite databases."""
        table_migrations: dict[str, tuple[tuple[str, str], ...]] = {
            "telemetry": (
                ("frame_id", "ALTER TABLE telemetry ADD COLUMN frame_id TEXT;"),
                ("zone", "ALTER TABLE telemetry ADD COLUMN zone TEXT NOT NULL DEFAULT '';"),
                (
                    "is_simulated",
                    "ALTER TABLE telemetry ADD COLUMN is_simulated INTEGER NOT NULL DEFAULT 1;",
                ),
            ),
            "frames": (
                ("annotated_image_path", "ALTER TABLE frames ADD COLUMN annotated_image_path TEXT;"),
                ("detection_error", "ALTER TABLE frames ADD COLUMN detection_error TEXT;"),
            ),
            "detections": (
                ("model_name", "ALTER TABLE detections ADD COLUMN model_name TEXT;"),
                ("class_id", "ALTER TABLE detections ADD COLUMN class_id INTEGER;"),
                ("track_id", "ALTER TABLE detections ADD COLUMN track_id INTEGER;"),
                ("detected_at", "ALTER TABLE detections ADD COLUMN detected_at TEXT;"),
            ),
            "security_events": (
                ("title", "ALTER TABLE security_events ADD COLUMN title TEXT NOT NULL DEFAULT '';"),
                ("explanation", "ALTER TABLE security_events ADD COLUMN explanation TEXT NOT NULL DEFAULT '';"),
                ("start_timestamp", "ALTER TABLE security_events ADD COLUMN start_timestamp TEXT NOT NULL DEFAULT '';"),
                ("end_timestamp", "ALTER TABLE security_events ADD COLUMN end_timestamp TEXT NOT NULL DEFAULT '';"),
                ("duration_sec", "ALTER TABLE security_events ADD COLUMN duration_sec REAL;"),
                ("frame_ids_json", "ALTER TABLE security_events ADD COLUMN frame_ids_json TEXT NOT NULL DEFAULT '[]';"),
                ("detection_ids_json", "ALTER TABLE security_events ADD COLUMN detection_ids_json TEXT NOT NULL DEFAULT '[]';"),
                ("object_labels_json", "ALTER TABLE security_events ADD COLUMN object_labels_json TEXT NOT NULL DEFAULT '[]';"),
                ("confidence_scores_json", "ALTER TABLE security_events ADD COLUMN confidence_scores_json TEXT NOT NULL DEFAULT '[]';"),
                ("triggered_rule", "ALTER TABLE security_events ADD COLUMN triggered_rule TEXT NOT NULL DEFAULT '';"),
                ("evidence_image_path", "ALTER TABLE security_events ADD COLUMN evidence_image_path TEXT;"),
                ("zone_source", "ALTER TABLE security_events ADD COLUMN zone_source TEXT NOT NULL DEFAULT 'Simulated';"),
                ("occurrence_count", "ALTER TABLE security_events ADD COLUMN occurrence_count INTEGER NOT NULL DEFAULT 1;"),
                ("object_class", "ALTER TABLE security_events ADD COLUMN object_class TEXT NOT NULL DEFAULT '';"),
                ("track_id", "ALTER TABLE security_events ADD COLUMN track_id INTEGER;"),
                ("timestamp_source", "ALTER TABLE security_events ADD COLUMN timestamp_source TEXT NOT NULL DEFAULT 'Simulated';"),
            ),
            "facility_zones": (
                ("enabled", "ALTER TABLE facility_zones ADD COLUMN enabled INTEGER NOT NULL DEFAULT 1;"),
                ("rules_json", "ALTER TABLE facility_zones ADD COLUMN rules_json TEXT NOT NULL DEFAULT '{}';"),
                ("metadata_json", "ALTER TABLE facility_zones ADD COLUMN metadata_json TEXT NOT NULL DEFAULT '{}';"),
            ),
            "frame_descriptions": (
                ("scene_category", "ALTER TABLE frame_descriptions ADD COLUMN scene_category TEXT NOT NULL DEFAULT 'Unknown';"),
                ("scene_confidence", "ALTER TABLE frame_descriptions ADD COLUMN scene_confidence REAL NOT NULL DEFAULT 0.0;"),
                ("scene_features_json", "ALTER TABLE frame_descriptions ADD COLUMN scene_features_json TEXT NOT NULL DEFAULT '{}';"),
            ),
        }
        for table_name, migrations in table_migrations.items():
            existing = {
                str(row["name"])
                for row in conn.execute(f"PRAGMA table_info({table_name});").fetchall()
            }
            for col_name, alter_sql in migrations:
                if col_name not in existing:
                    conn.execute(alter_sql)

    @staticmethod
    def _insert_telemetry_row(conn: sqlite3.Connection, record: TelemetryRecord) -> None:
        conn.execute(
            """
            INSERT INTO telemetry (
                telemetry_id, session_id, frame_id, timestamp, drone_id,
                latitude, longitude, altitude, speed_mps, heading_deg,
                battery_pct, zone, is_simulated, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                record.telemetry_id,
                record.session_id,
                record.frame_id,
                record.timestamp,
                record.drone_id,
                record.latitude,
                record.longitude,
                record.altitude,
                record.speed_mps,
                record.heading_deg,
                record.battery_pct,
                record.zone,
                1 if record.is_simulated else 0,
                record.created_at,
            ),
        )

    @staticmethod
    def _row_to_description(row: sqlite3.Row) -> FrameDescriptionRecord:
        keys = row.keys()
        raw_feats = (
            row["scene_features_json"]
            if "scene_features_json" in keys and row["scene_features_json"]
            else "{}"
        )
        return FrameDescriptionRecord(
            frame_id=str(row["frame_id"]),
            description=str(row["description"]),
            model_name=str(row["model_name"]),
            provider=str(row["provider"]),
            processing_status=str(row["processing_status"]),
            error_details=(
                str(row["error_details"]) if row["error_details"] is not None else None
            ),
            yolo_vlm_disagreement=bool(row["yolo_vlm_disagreement"]),
            disagreement_note=(
                str(row["disagreement_note"])
                if row["disagreement_note"] is not None
                else None
            ),
            scene_category=(
                str(row["scene_category"])
                if "scene_category" in keys and row["scene_category"]
                else "Unknown"
            ),
            scene_confidence=(
                float(row["scene_confidence"])
                if "scene_confidence" in keys and row["scene_confidence"] is not None
                else 0.0
            ),
            scene_features=json.loads(raw_feats),
            processed_at=str(row["processed_at"]),
        )

    @staticmethod
    def _row_to_telemetry(row: sqlite3.Row) -> TelemetryRecord:
        return TelemetryRecord(
            telemetry_id=str(row["telemetry_id"]),
            session_id=str(row["session_id"]),
            frame_id=str(row["frame_id"]) if row["frame_id"] is not None else None,
            timestamp=str(row["timestamp"]),
            drone_id=str(row["drone_id"]),
            latitude=float(row["latitude"]),
            longitude=float(row["longitude"]),
            altitude=float(row["altitude"]),
            speed_mps=float(row["speed_mps"]) if row["speed_mps"] is not None else 0.0,
            heading_deg=float(row["heading_deg"]) if row["heading_deg"] is not None else 0.0,
            battery_pct=float(row["battery_pct"]) if row["battery_pct"] is not None else 100.0,
            zone=str(row["zone"] or "Unknown"),
            is_simulated=bool(row["is_simulated"]),
            created_at=str(row["created_at"]),
        )

    @staticmethod
    def _insert_frame_row(conn: sqlite3.Connection, frame: FrameRecord) -> None:
        conn.execute(
            """
            INSERT INTO frames (
                frame_id, session_id, frame_number, timestamp, image_path,
                drone_id, latitude, longitude, altitude, zone,
                scene_description, processing_status, annotated_image_path,
                detection_error, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                frame.frame_id,
                frame.session_id,
                frame.frame_number,
                frame.timestamp,
                frame.image_path,
                frame.drone_id,
                frame.latitude,
                frame.longitude,
                frame.altitude,
                frame.zone,
                frame.scene_description,
                frame.processing_status,
                frame.annotated_image_path,
                frame.detection_error,
                frame.created_at,
            ),
        )

    @staticmethod
    def _insert_detection_row(conn: sqlite3.Connection, det: ObjectDetection) -> None:
        bbox_json = json.dumps(list(det.bbox)) if det.bbox is not None else None
        attributes_json = json.dumps(det.attributes, sort_keys=True)
        conn.execute(
            """
            INSERT INTO detections (
                detection_id, frame_id, object_label, confidence,
                bbox_json, attributes_json, model_name, class_id,
                track_id, detected_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                det.detection_id,
                det.frame_id,
                det.object_label,
                det.confidence,
                bbox_json,
                attributes_json,
                det.model_name,
                det.class_id,
                det.track_id,
                det.detected_at,
                det.created_at,
            ),
        )

    @staticmethod
    def _row_to_session(row: sqlite3.Row) -> MonitoringSession:
        return MonitoringSession(
            session_id=str(row["session_id"]),
            drone_id=str(row["drone_id"]),
            name=str(row["name"]),
            source_type=str(row["source_type"]),
            status=str(row["status"]),
            started_at=str(row["started_at"]),
            ended_at=str(row["ended_at"]) if row["ended_at"] is not None else None,
            is_simulated=bool(row["is_simulated"]),
            created_at=str(row["created_at"]),
        )

    @staticmethod
    def _row_to_frame(row: sqlite3.Row) -> FrameRecord:
        keys = row.keys()
        return FrameRecord(
            frame_id=str(row["frame_id"]),
            session_id=str(row["session_id"]),
            frame_number=int(row["frame_number"]),
            timestamp=str(row["timestamp"]),
            image_path=str(row["image_path"]) if row["image_path"] is not None else None,
            drone_id=str(row["drone_id"]),
            latitude=float(row["latitude"]),
            longitude=float(row["longitude"]),
            altitude=float(row["altitude"]),
            zone=str(row["zone"]),
            scene_description=str(row["scene_description"]),
            processing_status=str(row["processing_status"]),
            annotated_image_path=(
                str(row["annotated_image_path"])
                if "annotated_image_path" in keys and row["annotated_image_path"] is not None
                else None
            ),
            detection_error=(
                str(row["detection_error"])
                if "detection_error" in keys and row["detection_error"] is not None
                else None
            ),
            created_at=str(row["created_at"]),
        )

    @staticmethod
    def _row_to_detection(row: sqlite3.Row) -> ObjectDetection:
        keys = row.keys()
        raw_bbox = json.loads(row["bbox_json"]) if row["bbox_json"] is not None else None
        bbox = (
            (float(raw_bbox[0]), float(raw_bbox[1]), float(raw_bbox[2]), float(raw_bbox[3]))
            if raw_bbox is not None
            else None
        )
        attributes = json.loads(row["attributes_json"]) if row["attributes_json"] else {}
        return ObjectDetection(
            detection_id=str(row["detection_id"]),
            frame_id=str(row["frame_id"]),
            object_label=str(row["object_label"]),
            confidence=float(row["confidence"]),
            bbox=bbox,
            attributes=attributes,
            model_name=(
                str(row["model_name"])
                if "model_name" in keys and row["model_name"] is not None
                else None
            ),
            class_id=(
                int(row["class_id"])
                if "class_id" in keys and row["class_id"] is not None
                else None
            ),
            track_id=(
                int(row["track_id"])
                if "track_id" in keys and row["track_id"] is not None
                else None
            ),
            detected_at=(
                str(row["detected_at"])
                if "detected_at" in keys and row["detected_at"] is not None
                else None
            ),
            created_at=str(row["created_at"]),
        )
