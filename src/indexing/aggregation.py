"""Central object detection, tracking, and security-activity aggregation service."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Sequence

from src.database.models import FrameRecord, MonitoringSession, ObjectDetection
from src.database.repository import SQLiteRepository
from src.events.models import EventFilterQuery
from src.events.repository import SecurityEventRepository
from src.events.rules import consolidate_security_incidents
from src.vision.tracker import TrackSummary, compute_session_tracking_analytics


@dataclass(frozen=True)
class ClassAggregation:
    """Dynamic per-class detection and unique-track breakdown."""

    object_class: str
    frame_detections: int
    unique_tracked_objects: int
    untracked_detections: int


@dataclass(frozen=True)
class TrackingQualityMetrics:
    """Honest, measurable tracking quality statistics derived from stored records."""

    total_frame_detections: int
    tracked_detections: int
    untracked_detections: int
    unique_track_count: int
    unique_tracks_by_class: dict[str, int]
    tracking_association_pct: float
    avg_observations_per_track: float
    short_lived_tracks: int
    track_fragmentation: int


@dataclass(frozen=True)
class SceneTimelineEntry:
    """Chronological AI scene observation or transition within a video session."""

    frame_number: int
    timestamp: str
    scene_category: str
    scene_confidence: float
    description: str


@dataclass(frozen=True)
class EnvironmentSummary:
    """Video-level environment breakdown derived strictly from classified frames."""

    dominant_scene: str
    classified_frames_count: int
    scene_breakdown: tuple[tuple[str, int, float], ...]
    scene_timeline: tuple[SceneTimelineEntry, ...]
    environment_summary_text: str


@dataclass(frozen=True)
class SessionAggregation:
    """Complete aggregated metrics for a single video monitoring session."""

    session_id: str
    session_name: str
    status: str
    started_at: str
    is_simulated: bool
    total_frames: int
    total_frame_detections: int
    unique_tracked_objects: int
    untracked_detections: int
    uncertain_detections: int
    class_breakdown: tuple[ClassAggregation, ...]
    tracks: tuple[TrackSummary, ...]
    quality: TrackingQualityMetrics
    security_events_count: int
    consolidated_incidents_count: int
    alerts_requiring_review: int
    environment: EnvironmentSummary | None = None


@dataclass(frozen=True)
class GlobalAggregation:
    """Consistent global metrics aggregated across one or more sessions."""

    videos_analyzed: int
    total_frames: int
    total_frame_detections: int
    unique_tracked_objects: int
    untracked_detections: int
    uncertain_detections: int
    class_breakdown: tuple[ClassAggregation, ...]
    security_events_count: int
    consolidated_incidents_count: int
    alerts_requiring_review: int
    sessions: tuple[SessionAggregation, ...]


class SessionAnalyticsService:
    """Single source of truth for object counts, track histories, and quality metrics."""

    def __init__(
        self,
        db_repository: SQLiteRepository,
        event_repository: SecurityEventRepository | None = None,
    ) -> None:
        self.db_repository = db_repository
        self.event_repository = event_repository or SecurityEventRepository(db_repository)

    def aggregate_session(self, session_id: str) -> SessionAggregation | None:
        """Compute authoritative metrics for a single session."""
        self.db_repository.initialize()
        session = self.db_repository.get_session(session_id)
        if session is None:
            return None
        return self._aggregate_single(session)

    def aggregate_sessions(
        self, session_ids: Sequence[str] | None = None
    ) -> GlobalAggregation:
        """Compute authoritative metrics across all or selected sessions."""
        self.db_repository.initialize()
        all_sessions = self.db_repository.list_sessions()
        if session_ids is not None:
            wanted = set(session_ids)
            selected = [s for s in all_sessions if s.session_id in wanted]
        else:
            selected = all_sessions

        session_aggs = tuple(self._aggregate_single(s) for s in selected)

        class_frame_dets: Counter[str] = Counter()
        class_unique_tracks: Counter[str] = Counter()
        class_untracked: Counter[str] = Counter()

        for sa in session_aggs:
            for cb in sa.class_breakdown:
                class_frame_dets[cb.object_class] += cb.frame_detections
                class_unique_tracks[cb.object_class] += cb.unique_tracked_objects
                class_untracked[cb.object_class] += cb.untracked_detections

        all_classes = sorted(
            set(class_frame_dets) | set(class_unique_tracks) | set(class_untracked),
            key=lambda cls: (-class_unique_tracks[cls], -class_frame_dets[cls], cls),
        )
        global_classes = tuple(
            ClassAggregation(
                object_class=cls,
                frame_detections=class_frame_dets[cls],
                unique_tracked_objects=class_unique_tracks[cls],
                untracked_detections=class_untracked[cls],
            )
            for cls in all_classes
        )

        return GlobalAggregation(
            videos_analyzed=len(session_aggs),
            total_frames=sum(sa.total_frames for sa in session_aggs),
            total_frame_detections=sum(sa.total_frame_detections for sa in session_aggs),
            unique_tracked_objects=sum(sa.unique_tracked_objects for sa in session_aggs),
            untracked_detections=sum(sa.untracked_detections for sa in session_aggs),
            uncertain_detections=sum(sa.uncertain_detections for sa in session_aggs),
            class_breakdown=global_classes,
            security_events_count=sum(sa.security_events_count for sa in session_aggs),
            consolidated_incidents_count=sum(
                sa.consolidated_incidents_count for sa in session_aggs
            ),
            alerts_requiring_review=sum(sa.alerts_requiring_review for sa in session_aggs),
            sessions=session_aggs,
        )

    def _aggregate_single(self, session: MonitoringSession) -> SessionAggregation:
        frames = self.db_repository.get_frames_by_session(session.session_id, limit=1000)

        total_frame_dets = 0
        tracked_dets = 0
        untracked_dets = 0
        uncertain_dets = 0

        cls_frame_dets: Counter[str] = Counter()
        cls_track_ids: dict[str, set[int]] = defaultdict(set)
        cls_untracked: Counter[str] = Counter()
        tracked_pairs: list[tuple[FrameRecord, ObjectDetection]] = []

        for frame in frames:
            dets = self.db_repository.get_detections_by_frame(frame.frame_id)
            for det in dets:
                if det.attributes.get("uncertain", False):
                    uncertain_dets += 1
                    continue
                cls_name = det.object_label.strip().lower() or "unknown"
                total_frame_dets += 1
                cls_frame_dets[cls_name] += 1
                if det.track_id is not None:
                    tracked_dets += 1
                    cls_track_ids[cls_name].add(det.track_id)
                    tracked_pairs.append((frame, det))
                else:
                    untracked_dets += 1
                    cls_untracked[cls_name] += 1

        analytics = compute_session_tracking_analytics(session.session_id, tracked_pairs)

        # Compute per-track quality metrics
        unique_tracks_by_class: dict[str, int] = {}
        for tr in analytics.tracks:
            cls_key = tr.object_label.strip().lower() or "unknown"
            unique_tracks_by_class[cls_key] = unique_tracks_by_class.get(cls_key, 0) + 1

        all_classes = sorted(
            set(cls_frame_dets) | set(cls_track_ids) | set(cls_untracked),
            key=lambda cls: (-len(cls_track_ids[cls]), -cls_frame_dets[cls], cls),
        )
        class_breakdown = tuple(
            ClassAggregation(
                object_class=cls,
                frame_detections=cls_frame_dets[cls],
                unique_tracked_objects=unique_tracks_by_class.get(cls, 0),
                untracked_detections=cls_untracked[cls],
            )
            for cls in all_classes
        )

        unique_count = analytics.unique_track_count
        assoc_pct = (
            round((tracked_dets / total_frame_dets) * 100.0, 1)
            if total_frame_dets > 0
            else 0.0
        )
        avg_obs = (
            round(sum(tr.frame_count for tr in analytics.tracks) / unique_count, 2)
            if unique_count > 0
            else 0.0
        )
        short_lived = sum(1 for tr in analytics.tracks if tr.frame_count <= 2)
        fragmentation = sum(
            sum(
                1
                for a, b in zip(tr.frame_numbers, tr.frame_numbers[1:])
                if (b - a) > 1
            )
            for tr in analytics.tracks
        )

        quality = TrackingQualityMetrics(
            total_frame_detections=total_frame_dets,
            tracked_detections=tracked_dets,
            untracked_detections=untracked_dets,
            unique_track_count=unique_count,
            unique_tracks_by_class=dict(sorted(unique_tracks_by_class.items())),
            tracking_association_pct=assoc_pct,
            avg_observations_per_track=avg_obs,
            short_lived_tracks=short_lived,
            track_fragmentation=fragmentation,
        )

        events, _ = self.event_repository.list_events(
            EventFilterQuery(session_id=session.session_id, limit=200, offset=0)
        )
        incidents = consolidate_security_incidents(events)
        alerts_review = sum(1 for e in events if e.status in ("NEW", "REVIEWING"))

        # Aggregate AI scene understanding from stored frame_descriptions
        desc_map = self.db_repository.get_descriptions_for_frames(
            [f.frame_id for f in frames]
        )
        scene_counts: Counter[str] = Counter()
        scene_timeline: list[SceneTimelineEntry] = []
        transitions: list[str] = []
        last_cat: str | None = None

        for frame in sorted(frames, key=lambda f: f.frame_number):
            rec = desc_map.get(frame.frame_id)
            if rec is None or rec.processing_status != "completed":
                continue
            cat = rec.scene_category.strip() or "Unknown"
            scene_counts[cat] += 1
            if cat != last_cat:
                transitions.append(cat)
                last_cat = cat
                scene_timeline.append(
                    SceneTimelineEntry(
                        frame_number=frame.frame_number,
                        timestamp=frame.timestamp,
                        scene_category=cat,
                        scene_confidence=float(rec.scene_confidence),
                        description=rec.description,
                    )
                )

        classified_count = sum(scene_counts.values())
        if classified_count > 0:
            dominant_scene = max(
                scene_counts.items(), key=lambda kv: (kv[1], kv[0])
            )[0]
            scene_breakdown = tuple(
                (cat, cnt, round((cnt / classified_count) * 100.0, 1))
                for cat, cnt in sorted(scene_counts.items(), key=lambda kv: (-kv[1], kv[0]))
            )
            if classified_count == 1:
                env_text = (
                    f"1 frame classified: {dominant_scene}. "
                    "Classify additional sampled frames for percentage distribution."
                )
            else:
                parts = ", ".join(f"{pct:.0f}% {cat}" for cat, _, pct in scene_breakdown)
                trans_txt = (
                    f" Scene transitions: {' -> '.join(transitions)}."
                    if len(transitions) > 1
                    else ""
                )
                env_text = (
                    f"Observed environments across {classified_count} classified frame(s): "
                    f"{parts}.{trans_txt}"
                )
        else:
            dominant_scene = "Unknown"
            scene_breakdown = ()
            env_text = "No AI scene classifications stored for this video yet."

        environment = EnvironmentSummary(
            dominant_scene=dominant_scene,
            classified_frames_count=classified_count,
            scene_breakdown=scene_breakdown,
            scene_timeline=tuple(scene_timeline),
            environment_summary_text=env_text,
        )

        return SessionAggregation(
            session_id=session.session_id,
            session_name=session.name,
            status=session.status,
            started_at=session.started_at,
            is_simulated=session.is_simulated,
            total_frames=len(frames),
            total_frame_detections=total_frame_dets,
            unique_tracked_objects=unique_count,
            untracked_detections=untracked_dets,
            uncertain_detections=uncertain_dets,
            class_breakdown=class_breakdown,
            tracks=analytics.tracks,
            quality=quality,
            security_events_count=len(events),
            consolidated_incidents_count=len(incidents),
            alerts_requiring_review=alerts_review,
            environment=environment,
        )
