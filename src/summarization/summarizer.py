"""Automated patrol and multi-session video summarization backed by SQLite."""

from collections import Counter
from dataclasses import dataclass, field
from typing import Protocol, Sequence

from src.database.repository import SQLiteRepository
from src.events.models import EventFilterQuery
from src.events.repository import SecurityEventRepository
from src.indexing.aggregation import SessionAnalyticsService
from src.vision.detector import SECURITY_RELEVANT_CLASSES


@dataclass(frozen=True)
class PatrolSummary:
    """Structured single-video or multi-session patrol summary report."""

    patrol_id: str
    overview: str
    total_events: int
    high_priority_alerts: int
    session_names: tuple[str, ...] = ()
    total_frames: int = 0
    confident_detections: int = 0
    uncertain_detections: int = 0
    unique_tracked_objects: int = 0
    untracked_detections: int = 0
    object_counts: dict[str, int] = field(default_factory=dict)
    unique_object_counts: dict[str, int] = field(default_factory=dict)
    events_by_severity: dict[str, int] = field(default_factory=dict)
    important_timestamps: tuple[str, ...] = ()
    review_required_count: int = 0
    has_simulated_telemetry: bool = False
    limitations: tuple[str, ...] = ()


class PatrolSummarizer(Protocol):
    """Interface for generating executive and shift patrol summaries."""

    def summarize_patrol(self, patrol_id: str) -> PatrolSummary:
        """Generate a concise summary for a single patrol/video session."""
        ...


class SQLitePatrolSummarizer:
    """Generates deterministic, evidence-backed summaries from SQLite."""

    def __init__(
        self,
        db_repository: SQLiteRepository,
        event_repository: SecurityEventRepository | None = None,
        security_classes_only: bool = True,
    ) -> None:
        self.db_repository = db_repository
        self.event_repository = event_repository or SecurityEventRepository(db_repository)
        self.security_classes_only = bool(security_classes_only)

    def summarize_patrol(self, patrol_id: str) -> PatrolSummary:
        """Summarize a single monitoring session by `patrol_id` (`session_id`)."""
        self.db_repository.initialize()
        session = self.db_repository.get_session(patrol_id)
        if session is None:
            return PatrolSummary(
                patrol_id=patrol_id,
                overview=f"No monitoring session found for ID '{patrol_id}'.",
                total_events=0,
                high_priority_alerts=0,
                limitations=("Session not found in SQLite database.",),
            )
        return self._summarize_sessions([session], summary_id=patrol_id)

    def summarize_multiple(
        self, session_ids: Sequence[str] | None = None
    ) -> PatrolSummary:
        """Summarize multiple sessions (or all stored sessions when `session_ids` is None)."""
        self.db_repository.initialize()
        all_sessions = self.db_repository.list_sessions()
        if session_ids is not None:
            wanted = set(session_ids)
            selected = [s for s in all_sessions if s.session_id in wanted]
            label = f"multi-{len(selected)}-sessions"
        else:
            selected = all_sessions
            label = "all-sessions"

        if not selected:
            return PatrolSummary(
                patrol_id=label,
                overview="No monitoring sessions are stored in the database yet.",
                total_events=0,
                high_priority_alerts=0,
                limitations=("No patrol data available to summarize.",),
            )
        return self._summarize_sessions(selected, summary_id=label)

    def _summarize_sessions(self, sessions: list, summary_id: str) -> PatrolSummary:
        agg = SessionAnalyticsService(
            self.db_repository, self.event_repository
        ).aggregate_sessions([s.session_id for s in sessions])

        total_frames = agg.total_frames
        uncertain_count = agg.uncertain_detections
        legacy_excluded_count = 0
        security_set = {c.lower() for c in SECURITY_RELEVANT_CLASSES}
        object_counts: Counter[str] = Counter()
        unique_object_counts: Counter[str] = Counter()
        sev_counts: Counter[str] = Counter()
        important_ts: list[str] = []
        total_events = 0
        review_required = 0
        any_simulated = any(s.is_simulated for s in sessions)

        for cb in agg.class_breakdown:
            if self.security_classes_only and cb.object_class.strip().lower() not in security_set:
                legacy_excluded_count += cb.frame_detections
            else:
                object_counts[cb.object_class] += cb.frame_detections
                unique_object_counts[cb.object_class] += cb.unique_tracked_objects

        security_count = sum(object_counts.values())
        confident_count = agg.total_frame_detections
        unique_tracked_objects = agg.unique_tracked_objects
        untracked_detections = agg.untracked_detections

        for sess in sessions:
            events, _ = self.event_repository.list_events(
                EventFilterQuery(session_id=sess.session_id, limit=200, offset=0)
            )
            total_events += len(events)
            for ev in events:
                sev_counts[ev.severity] += 1
                if ev.status in ("NEW", "REVIEWING"):
                    review_required += 1
                if ev.start_timestamp not in important_ts:
                    important_ts.append(ev.start_timestamp)

        high_priority = sev_counts.get("HIGH", 0) + sev_counts.get("CRITICAL", 0)
        obj_txt = (
            ", ".join(f"{cnt} {lbl}" for lbl, cnt in sorted(object_counts.items()))
            if object_counts
            else "none"
        )

        sec_note = (
            f" [{security_count} security-relevant: {obj_txt}; {legacy_excluded_count} other]"
            if legacy_excluded_count > 0
            else f" ({obj_txt})"
        )
        overview = (
            f"Summarized {len(sessions)} session(s) covering {total_frames} frame(s): "
            f"{unique_tracked_objects} unique tracked object(s), "
            f"{confident_count} confident frame detection(s){sec_note}, "
            f"{untracked_detections} untracked detection(s), and "
            f"{uncertain_count} uncertain detection(s) (excluded from counts/alerts). "
            f"Generated {total_events} security event(s) ({high_priority} High/Critical; "
            f"{review_required} awaiting human review)."
        )

        limitations: list[str] = []
        if any_simulated:
            limitations.append(
                "Drone GPS coordinates and zone assignments are from simulated telemetry "
                "and do not verify real-world restricted-zone intrusion."
            )
        if uncertain_count > 0:
            limitations.append(
                f"{uncertain_count} low-confidence detection(s) were tagged as uncertain "
                "and excluded from confirmed object counts and security events."
            )
        if legacy_excluded_count > 0:
            limitations.append(
                f"{legacy_excluded_count} legacy non-security detection(s) from earlier sessions "
                "were excluded to enforce consistent 6-class security filtering."
            )
        limitations.append(
            "Pretrained COCO object detection does not establish individual person identity."
        )

        return PatrolSummary(
            patrol_id=summary_id,
            overview=overview,
            total_events=total_events,
            high_priority_alerts=high_priority,
            session_names=tuple(s.name for s in sessions),
            total_frames=total_frames,
            confident_detections=confident_count,
            uncertain_detections=uncertain_count,
            unique_tracked_objects=unique_tracked_objects,
            untracked_detections=untracked_detections,
            object_counts=dict(object_counts),
            unique_object_counts=dict(unique_object_counts),
            events_by_severity=dict(sev_counts),
            important_timestamps=tuple(sorted(important_ts)[:10]),
            review_required_count=review_required,
            has_simulated_telemetry=any_simulated,
            limitations=tuple(limitations),
        )
