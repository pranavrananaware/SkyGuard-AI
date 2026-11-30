"""SQLite-backed evidence retriever for grounded security analysis."""

from pydantic import BaseModel, Field

from src.database.models import MonitoringSession
from src.database.repository import SQLiteRepository
from src.events.models import EventFilterQuery, EventSeverity, SecurityEventRecord
from src.events.repository import SecurityEventRepository
from src.indexing.search import FrameSearchQuery, SQLiteFrameSearchService


class EvidenceQuery(BaseModel):
    """Structured query parameters for retrieving patrol evidence from SQLite."""

    session_id: str | None = None
    start_timestamp: str | None = None
    end_timestamp: str | None = None
    object_label: str | None = None
    zone: str | None = None
    event_type: str | None = None
    severity: EventSeverity | None = None
    include_uncertain: bool = True
    limit: int = Field(default=25, ge=1, le=200)


class EvidenceDetection(BaseModel):
    """Detection evidence item tied to a retrieved frame."""

    detection_id: str
    label: str
    confidence: float
    bbox: tuple[float, float, float, float] | None = None
    uncertain: bool = False
    model_name: str | None = None
    track_id: int | None = None


class EvidenceFrame(BaseModel):
    """Frame evidence item with telemetry, zone, and detections."""

    frame_id: str
    session_id: str
    frame_number: int
    timestamp: str
    zone: str
    image_path: str | None = None
    annotated_image_path: str | None = None
    latitude: float
    longitude: float
    altitude: float
    is_simulated_telemetry: bool = True
    vlm_description: str | None = None
    vlm_model: str | None = None
    vlm_status: str | None = None
    yolo_vlm_disagreement: bool = False
    disagreement_note: str | None = None
    detections: list[EvidenceDetection] = Field(default_factory=list)


class EvidenceBundle(BaseModel):
    """Grounded evidence bundle retrieved directly from SQLite."""

    query: EvidenceQuery
    sessions: list[MonitoringSession] = Field(default_factory=list)
    frames: list[EvidenceFrame] = Field(default_factory=list)
    events: list[SecurityEventRecord] = Field(default_factory=list)
    has_simulated_telemetry: bool = False
    total_confident_detections: int = 0
    total_uncertain_detections: int = 0


class SQLiteEvidenceRetriever:
    """Retrieves real frames, detections, telemetry, and security events from SQLite."""

    def __init__(self, db_repository: SQLiteRepository) -> None:
        self.db_repository = db_repository
        self.search_service = SQLiteFrameSearchService(db_repository)
        self.event_repository = SecurityEventRepository(db_repository)

    def retrieve(self, query: EvidenceQuery | None = None) -> EvidenceBundle:
        """Query SQLite and assemble an `EvidenceBundle` without inventing records."""
        self.db_repository.initialize()
        q = query or EvidenceQuery()

        all_sessions = self.db_repository.list_sessions()
        session_map = {s.session_id: s for s in all_sessions}

        events, _ = self.event_repository.list_events(
            EventFilterQuery(
                session_id=q.session_id,
                zone=q.zone,
                event_type=q.event_type,
                severity=q.severity,
                limit=q.limit,
                offset=0,
            )
        )
        if q.start_timestamp:
            events = [e for e in events if e.end_timestamp >= q.start_timestamp]
        if q.end_timestamp:
            events = [e for e in events if e.start_timestamp <= q.end_timestamp]
        if q.object_label:
            lbl_lower = q.object_label.strip().lower()
            events = [
                e for e in events if any(lbl_lower == o.lower() for o in e.object_labels)
            ]

        search_resp = self.search_service.search_frames(
            FrameSearchQuery(
                session_id=q.session_id,
                start_timestamp=q.start_timestamp,
                end_timestamp=q.end_timestamp,
                object_label=q.object_label,
                zone=q.zone,
                event_type=q.event_type,
                limit=q.limit,
                offset=0,
            )
        )

        # If event severity filtered events, narrow frames to those linked to matching events
        if q.severity is not None and events:
            linked_fids = {fid for ev in events for fid in ev.frame_ids}
            frame_items = [it for it in search_resp.results if it.frame.frame_id in linked_fids]
        elif q.severity is not None and not events:
            frame_items = []
        else:
            frame_items = list(search_resp.results)
            if q.session_id is None:
                extra_fids = self._find_matching_vlm_frame_ids(q, limit=5)
                seen_fids = {it.frame.frame_id for it in frame_items}
                for fid in extra_fids:
                    if fid not in seen_fids:
                        comp = self.db_repository.get_frame_with_detections(fid)
                        if comp is not None:
                            frame_items.append(comp)
                            seen_fids.add(fid)
                frame_items.sort(
                    key=lambda it: (it.frame.timestamp, -it.frame.frame_number),
                    reverse=True,
                )

        evidence_frames: list[EvidenceFrame] = []
        confident_count = 0
        uncertain_count = 0
        any_simulated = False
        referenced_session_ids: set[str] = set()

        frame_id_list = [it.frame.frame_id for it in frame_items]
        descriptions_by_frame = self.db_repository.get_descriptions_for_frames(frame_id_list)

        for item in frame_items:
            frame = item.frame
            vlm_rec = descriptions_by_frame.get(frame.frame_id)
            referenced_session_ids.add(frame.session_id)
            sess = session_map.get(frame.session_id)
            tel = self.db_repository.get_telemetry_by_frame(frame.frame_id)
            is_sim = (
                tel.is_simulated
                if tel is not None
                else (sess.is_simulated if sess is not None else True)
            )
            if is_sim:
                any_simulated = True

            det_items: list[EvidenceDetection] = []
            for d in item.detections:
                is_unc = bool(d.attributes.get("uncertain", False))
                if is_unc and not q.include_uncertain:
                    continue
                if is_unc:
                    uncertain_count += 1
                else:
                    confident_count += 1
                det_items.append(
                    EvidenceDetection(
                        detection_id=d.detection_id,
                        label=d.object_label,
                        confidence=d.confidence,
                        bbox=d.bbox,
                        uncertain=is_unc,
                        model_name=d.model_name,
                        track_id=d.track_id,
                    )
                )

            evidence_frames.append(
                EvidenceFrame(
                    frame_id=frame.frame_id,
                    session_id=frame.session_id,
                    frame_number=frame.frame_number,
                    timestamp=frame.timestamp,
                    zone=frame.zone,
                    image_path=frame.image_path,
                    annotated_image_path=frame.annotated_image_path,
                    latitude=frame.latitude,
                    longitude=frame.longitude,
                    altitude=frame.altitude,
                    is_simulated_telemetry=is_sim,
                    vlm_description=(
                        vlm_rec.description
                        if vlm_rec is not None and vlm_rec.processing_status == "completed"
                        else None
                    ),
                    vlm_model=vlm_rec.model_name if vlm_rec is not None else None,
                    vlm_status=vlm_rec.processing_status if vlm_rec is not None else None,
                    yolo_vlm_disagreement=(
                        vlm_rec.yolo_vlm_disagreement if vlm_rec is not None else False
                    ),
                    disagreement_note=(
                        vlm_rec.disagreement_note if vlm_rec is not None else None
                    ),
                    detections=det_items,
                )
            )

        for ev in events:
            referenced_session_ids.add(ev.session_id)
            if ev.zone_source == "Simulated":
                any_simulated = True

        matched_sessions = [
            session_map[sid] for sid in referenced_session_ids if sid in session_map
        ]
        if not matched_sessions and q.session_id and q.session_id in session_map:
            matched_sessions = [session_map[q.session_id]]

        return EvidenceBundle(
            query=q,
            sessions=matched_sessions,
            frames=evidence_frames,
            events=events,
            has_simulated_telemetry=any_simulated,
            total_confident_detections=confident_count,
            total_uncertain_detections=uncertain_count,
        )

    def _find_matching_vlm_frame_ids(
        self, query: EvidenceQuery, limit: int = 5
    ) -> list[str]:
        """Find recent frame_ids with completed VLM descriptions matching `query` filters."""
        where_clauses = ["fd.processing_status = 'completed'"]
        params: list[object] = []
        joins = ["INNER JOIN frame_descriptions fd ON fd.frame_id = f.frame_id"]

        if query.object_label:
            joins.append("INNER JOIN detections d ON d.frame_id = f.frame_id")
            where_clauses.append("LOWER(d.object_label) = LOWER(?)")
            params.append(query.object_label.strip())
        if query.zone:
            where_clauses.append("LOWER(f.zone) = LOWER(?)")
            params.append(query.zone.strip())
        if query.start_timestamp:
            where_clauses.append("f.timestamp >= ?")
            params.append(query.start_timestamp.strip())
        if query.end_timestamp:
            where_clauses.append("f.timestamp <= ?")
            params.append(query.end_timestamp.strip())
        if query.event_type:
            joins.append("INNER JOIN security_events se ON se.frame_id = f.frame_id")
            where_clauses.append("LOWER(se.event_type) = LOWER(?)")
            params.append(query.event_type.strip())

        sql = f"""
            SELECT DISTINCT f.frame_id, f.timestamp, f.frame_number
            FROM frames f
            {' '.join(joins)}
            WHERE {' AND '.join(where_clauses)}
            ORDER BY f.timestamp DESC, f.frame_number ASC
            LIMIT ?;
        """
        with self.db_repository.connect() as conn:
            rows = conn.execute(sql, [*params, limit]).fetchall()
        return [str(r["frame_id"]) for r in rows]
