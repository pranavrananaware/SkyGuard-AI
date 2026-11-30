"""SQLite repository for security events with deduplication, filtering, and status updates."""

from dataclasses import dataclass
import json
import sqlite3
from typing import Sequence

from src.database.repository import SQLiteRepository
from src.events.models import (
    EventFilterQuery,
    EventStatus,
    SecurityEventRecord,
    VALID_EVENT_STATUSES,
)


@dataclass(frozen=True)
class EventSummaryCounts:
    """Aggregated event counts for dashboard metrics."""

    total: int
    by_severity: dict[str, int]
    by_type: dict[str, int]
    by_status: dict[str, int]


class SecurityEventRepository:
    """Persistence layer for security events backed by SQLiteRepository."""

    def __init__(self, db_repository: SQLiteRepository) -> None:
        self._db = db_repository

    def upsert_events(
        self, events: Sequence[SecurityEventRecord]
    ) -> tuple[int, int]:
        """Insert new events transactionally while skipping existing event_ids."""
        self._db.initialize()
        if not events:
            return 0, 0

        inserted = 0
        skipped = 0
        with self._db.connect() as conn:
            with conn:
                for event in events:
                    existing = conn.execute(
                        "SELECT 1 FROM security_events WHERE event_id = ?;",
                        (event.event_id,),
                    ).fetchone()
                    if existing is not None:
                        skipped += 1
                        continue
                    self._insert_event_row(conn, event)
                    inserted += 1
        return inserted, skipped

    def get_event_by_id(self, event_id: str) -> SecurityEventRecord | None:
        """Retrieve a single security event by ID."""
        self._db.initialize()
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM security_events WHERE event_id = ?;",
                (event_id,),
            ).fetchone()
        return self._row_to_event(row) if row is not None else None

    def list_events(
        self, query: EventFilterQuery | None = None
    ) -> tuple[list[SecurityEventRecord], int]:
        """Filter and paginate security events, returning `(events, total_count)`."""
        self._db.initialize()
        q = query or EventFilterQuery()

        where_clauses: list[str] = []
        params: list[object] = []

        if q.date is not None:
            where_clauses.append("substr(start_timestamp, 1, 10) = ?")
            params.append(q.date)
        if q.event_type is not None:
            where_clauses.append("event_type = ?")
            params.append(q.event_type)
        if q.severity is not None:
            where_clauses.append("severity = ?")
            params.append(q.severity)
        if q.zone is not None:
            where_clauses.append("LOWER(zone) = LOWER(?)")
            params.append(q.zone)
        if q.status is not None:
            where_clauses.append("status = ?")
            params.append(q.status)
        if q.session_id is not None:
            where_clauses.append("session_id = ?")
            params.append(q.session_id)

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        with self._db.connect() as conn:
            total = int(
                conn.execute(
                    f"SELECT COUNT(*) FROM security_events {where_sql};",
                    params,
                ).fetchone()[0]
            )
            if total == 0:
                return [], 0

            rows = conn.execute(
                f"""
                SELECT * FROM security_events
                {where_sql}
                ORDER BY start_timestamp DESC, created_at DESC, event_id ASC
                LIMIT ? OFFSET ?;
                """,
                [*params, q.limit, q.offset],
            ).fetchall()

        return [self._row_to_event(r) for r in rows], total

    def update_event_status(
        self, event_id: str, new_status: EventStatus
    ) -> SecurityEventRecord | None:
        """Update an event's human-review status (`NEW`, `REVIEWING`, `CONFIRMED`, `DISMISSED`)."""
        if new_status not in VALID_EVENT_STATUSES:
            raise ValueError(f"Invalid event status: {new_status!r}")
        self._db.initialize()
        with self._db.connect() as conn:
            with conn:
                cursor = conn.execute(
                    "UPDATE security_events SET status = ? WHERE event_id = ?;",
                    (new_status, event_id),
                )
                if cursor.rowcount == 0:
                    return None
        return self.get_event_by_id(event_id)

    def get_summary_counts(self) -> EventSummaryCounts:
        """Return total counts grouped by severity, event_type, and status."""
        self._db.initialize()
        with self._db.connect() as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM security_events;").fetchone()[0])
            sev_rows = conn.execute(
                "SELECT severity, COUNT(*) AS cnt FROM security_events GROUP BY severity;"
            ).fetchall()
            type_rows = conn.execute(
                "SELECT event_type, COUNT(*) AS cnt FROM security_events GROUP BY event_type;"
            ).fetchall()
            status_rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM security_events GROUP BY status;"
            ).fetchall()

        return EventSummaryCounts(
            total=total,
            by_severity={str(r["severity"]): int(r["cnt"]) for r in sev_rows},
            by_type={str(r["event_type"]): int(r["cnt"]) for r in type_rows},
            by_status={str(r["status"]): int(r["cnt"]) for r in status_rows},
        )

    def get_distinct_zones(self) -> list[str]:
        """Return sorted distinct zone names present in security_events."""
        self._db.initialize()
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT zone FROM security_events ORDER BY zone ASC;"
            ).fetchall()
        return [str(r["zone"]) for r in rows]

    @staticmethod
    def _insert_event_row(
        conn: sqlite3.Connection, event: SecurityEventRecord
    ) -> None:
        primary_frame_id = event.frame_ids[0] if event.frame_ids else None
        conn.execute(
            """
            INSERT INTO security_events (
                event_id, session_id, frame_id, event_type, severity, zone,
                timestamp, summary, status, title, explanation,
                start_timestamp, end_timestamp, duration_sec,
                frame_ids_json, detection_ids_json, object_labels_json,
                confidence_scores_json, triggered_rule, evidence_image_path,
                zone_source, occurrence_count, object_class, track_id,
                timestamp_source, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                event.event_id,
                event.session_id,
                primary_frame_id,
                event.event_type,
                event.severity,
                event.zone,
                event.start_timestamp,
                event.title,
                event.status,
                event.title,
                event.explanation,
                event.start_timestamp,
                event.end_timestamp,
                event.duration_sec,
                json.dumps(event.frame_ids),
                json.dumps(event.detection_ids),
                json.dumps(event.object_labels),
                json.dumps(event.confidence_scores),
                event.triggered_rule,
                event.evidence_image_path,
                event.zone_source,
                event.occurrence_count,
                event.object_class,
                event.track_id,
                event.timestamp_source,
                event.created_at,
            ),
        )

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> SecurityEventRecord:
        keys = row.keys()
        frame_ids = json.loads(row["frame_ids_json"]) if row["frame_ids_json"] else []
        if not frame_ids and row["frame_id"]:
            frame_ids = [str(row["frame_id"])]
        start_ts = str(row["start_timestamp"] or row["timestamp"])
        end_ts = str(row["end_timestamp"] or row["timestamp"])
        zone_source = (
            str(row["zone_source"])
            if "zone_source" in keys and row["zone_source"] in ("Simulated", "Real")
            else "Simulated"
        )
        return SecurityEventRecord(
            event_id=str(row["event_id"]),
            session_id=str(row["session_id"]),
            event_type=str(row["event_type"]),
            severity=str(row["severity"]),  # type: ignore[arg-type]
            title=str(row["title"] or row["summary"]),
            explanation=str(row["explanation"] or row["summary"]),
            zone=str(row["zone"]),
            start_timestamp=start_ts,
            end_timestamp=end_ts,
            duration_sec=(
                float(row["duration_sec"]) if row["duration_sec"] is not None else None
            ),
            frame_ids=[str(x) for x in frame_ids],
            detection_ids=[str(x) for x in json.loads(row["detection_ids_json"] or "[]")],
            object_labels=[str(x) for x in json.loads(row["object_labels_json"] or "[]")],
            confidence_scores=[
                float(x) for x in json.loads(row["confidence_scores_json"] or "[]")
            ],
            triggered_rule=str(row["triggered_rule"] or row["event_type"]),
            evidence_image_path=(
                str(row["evidence_image_path"])
                if row["evidence_image_path"] is not None
                else None
            ),
            zone_source=zone_source,  # type: ignore[arg-type]
            occurrence_count=(
                int(row["occurrence_count"])
                if "occurrence_count" in keys and row["occurrence_count"] is not None
                else 1
            ),
            object_class=(
                str(row["object_class"])
                if "object_class" in keys and row["object_class"] is not None
                else ""
            ),
            track_id=(
                int(row["track_id"])
                if "track_id" in keys and row["track_id"] is not None
                else None
            ),
            timestamp_source=(
                str(row["timestamp_source"])  # type: ignore[arg-type]
                if "timestamp_source" in keys and row["timestamp_source"] in ("Simulated", "Real")
                else zone_source
            ),
            created_at=str(row["created_at"]),
            status=str(row["status"]),  # type: ignore[arg-type]
        )
