"""Structured SQLite frame indexing and search service for SkyGuard AI."""

from datetime import datetime
from typing import Protocol, Sequence

from pydantic import BaseModel, Field, field_validator, model_validator

from src.database.models import FrameRecord, ObjectDetection
from src.database.repository import SQLiteRepository
from src.vision.detector import SECURITY_RELEVANT_CLASSES


def _parse_optional_iso(value: str | None) -> datetime | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    try:
        return datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 timestamp filter: {value!r}") from exc


def _escape_like(value: str) -> str:
    """Escape SQL LIKE wildcards so user input is matched literally."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class FrameSearchQuery(BaseModel):
    """Structured filter and pagination parameters for searching indexed frames."""

    object_label: str | None = None
    min_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    zone: str | None = None
    session_id: str | None = None
    start_timestamp: str | None = None
    end_timestamp: str | None = None
    keyword: str | None = None
    event_type: str | None = None
    scene_category: str | None = None
    security_classes_only: bool = False
    limit: int = Field(default=20, ge=1, le=200)
    offset: int = Field(default=0, ge=0)

    @field_validator("object_label", "zone", "session_id", "keyword", "event_type", "scene_category")
    @classmethod
    def _strip_empty_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None

    @model_validator(mode="after")
    def _validate_time_range(self) -> "FrameSearchQuery":
        start_dt = _parse_optional_iso(self.start_timestamp)
        end_dt = _parse_optional_iso(self.end_timestamp)
        if start_dt is not None and end_dt is not None and start_dt > end_dt:
            raise ValueError("start_timestamp must be earlier than or equal to end_timestamp.")
        return self


class FrameSearchResult(BaseModel):
    """Represents a matching indexed frame with its detections and metadata."""

    frame: FrameRecord
    detections: list[ObjectDetection] = Field(default_factory=list)
    event_types: list[str] = Field(default_factory=list)


class FrameSearchResponse(BaseModel):
    """Paginated response returned by the frame search service."""

    results: list[FrameSearchResult] = Field(default_factory=list)
    total_count: int = 0
    limit: int
    offset: int


class FrameSearchIndex(Protocol):
    """Interface for querying indexed video frames."""

    def search_frames(self, query: FrameSearchQuery) -> FrameSearchResponse:
        """Search indexed frames using structured filters and pagination."""
        ...


class SQLiteFrameSearchService:
    """SQLite-backed structured frame search service."""

    def __init__(self, repository: SQLiteRepository) -> None:
        self.repository = repository

    def search_frames(self, query: FrameSearchQuery) -> FrameSearchResponse:
        """Execute a parameterized SQLite search across frames, detections, and events."""
        where_clauses: list[str] = []
        params: list[object] = []
        join_detections = False
        join_events = False

        if query.object_label is not None:
            join_detections = True
            where_clauses.append("LOWER(d.object_label) = LOWER(?)")
            params.append(query.object_label)

        security_set = {c.lower() for c in SECURITY_RELEVANT_CLASSES}
        if query.security_classes_only:
            join_detections = True
            placeholders = ",".join("?" for _ in SECURITY_RELEVANT_CLASSES)
            where_clauses.append(f"LOWER(d.object_label) IN ({placeholders})")
            params.extend(c.lower() for c in SECURITY_RELEVANT_CLASSES)

        if query.min_confidence is not None and query.min_confidence > 0.0:
            join_detections = True
            where_clauses.append("d.confidence >= ?")
            params.append(float(query.min_confidence))

        if query.zone is not None:
            where_clauses.append("LOWER(f.zone) = LOWER(?)")
            params.append(query.zone)

        if query.session_id is not None:
            where_clauses.append("f.session_id = ?")
            params.append(query.session_id)

        if query.start_timestamp is not None and query.start_timestamp.strip():
            where_clauses.append("f.timestamp >= ?")
            params.append(query.start_timestamp.strip())

        if query.end_timestamp is not None and query.end_timestamp.strip():
            where_clauses.append("f.timestamp <= ?")
            params.append(query.end_timestamp.strip())

        if query.keyword is not None:
            where_clauses.append("LOWER(f.scene_description) LIKE LOWER(?) ESCAPE '\\'")
            params.append(f"%{_escape_like(query.keyword)}%")

        if query.event_type is not None:
            join_events = True
            where_clauses.append("LOWER(se.event_type) = LOWER(?)")
            params.append(query.event_type)

        join_descriptions = False
        if query.scene_category is not None:
            join_descriptions = True
            where_clauses.append("LOWER(fd.scene_category) = LOWER(?)")
            params.append(query.scene_category)

        joins: list[str] = []
        if join_detections:
            joins.append("INNER JOIN detections d ON d.frame_id = f.frame_id")
        if join_events:
            joins.append("INNER JOIN security_events se ON se.frame_id = f.frame_id")
        if join_descriptions:
            joins.append("INNER JOIN frame_descriptions fd ON fd.frame_id = f.frame_id")

        join_sql = "\n".join(joins)
        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        count_sql = f"""
            SELECT COUNT(DISTINCT f.frame_id) AS total
            FROM frames f
            {join_sql}
            {where_sql};
        """

        ids_sql = f"""
            SELECT DISTINCT f.frame_id, f.timestamp, f.frame_number
            FROM frames f
            {join_sql}
            {where_sql}
            ORDER BY f.timestamp DESC, f.frame_number ASC
            LIMIT ? OFFSET ?;
        """

        with self.repository.connect() as conn:
            total_row = conn.execute(count_sql, params).fetchone()
            total_count = int(total_row["total"]) if total_row is not None else 0

            if total_count == 0:
                return FrameSearchResponse(
                    results=[],
                    total_count=0,
                    limit=query.limit,
                    offset=query.offset,
                )

            id_rows = conn.execute(
                ids_sql, [*params, query.limit, query.offset]
            ).fetchall()

        results: list[FrameSearchResult] = []
        for row in id_rows:
            composite = self.repository.get_frame_with_detections(str(row["frame_id"]))
            if composite is not None:
                dets = composite.detections
                if query.security_classes_only:
                    dets = [d for d in dets if d.object_label.strip().lower() in security_set]
                if query.object_label is not None:
                    target_lbl = query.object_label.strip().lower()
                    dets = [d for d in dets if d.object_label.strip().lower() == target_lbl]
                if query.min_confidence is not None and query.min_confidence > 0.0:
                    min_conf = float(query.min_confidence)
                    dets = [d for d in dets if d.confidence >= min_conf]

                # Deduplicate identical detection records (same label, confidence, bbox)
                deduped_dets: list[ObjectDetection] = []
                seen_keys: set[tuple[str, float, tuple[float, float, float, float] | None]] = set()
                for d in dets:
                    key = (d.object_label.strip().lower(), round(d.confidence, 4), d.bbox)
                    if key not in seen_keys:
                        seen_keys.add(key)
                        deduped_dets.append(d)

                results.append(
                    FrameSearchResult(
                        frame=composite.frame,
                        detections=deduped_dets,
                        event_types=composite.event_types,
                    )
                )

        return FrameSearchResponse(
            results=results,
            total_count=total_count,
            limit=query.limit,
            offset=query.offset,
        )

    def search(self, query_text: str, limit: int = 10) -> Sequence[FrameSearchResult]:
        """Convenience keyword search across scene descriptions."""
        return self.search_frames(
            FrameSearchQuery(keyword=query_text, limit=limit, offset=0)
        ).results
