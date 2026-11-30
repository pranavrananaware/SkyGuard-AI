"""Event generation service coordinating DB reads, rule evaluation, and persistence."""

from dataclasses import dataclass

from src.context.zone_repository import FacilityZoneRepository
from src.database.models import FrameWithDetections
from src.database.repository import SQLiteRepository
from src.events.models import SecurityEventRecord, SecurityRuleConfig
from src.events.repository import SecurityEventRepository
from src.events.rules import RuleEvaluationService


@dataclass(frozen=True)
class EventGenerationSummary:
    """Outcome summary of evaluating security rules over one or more sessions."""

    sessions_evaluated: int
    frames_inspected: int
    events_generated: int
    events_inserted: int
    duplicates_skipped: int
    events: tuple[SecurityEventRecord, ...] = ()


class EventGenerationService:
    """Evaluates stored frames and detections to generate deduplicated security events."""

    def __init__(
        self,
        db_repository: SQLiteRepository,
        rule_config: SecurityRuleConfig | None = None,
        event_repository: SecurityEventRepository | None = None,
    ) -> None:
        self.db_repository = db_repository
        self.rule_config = rule_config or SecurityRuleConfig()
        self.event_repository = event_repository or SecurityEventRepository(db_repository)
        self.zone_repository = FacilityZoneRepository(db_repository)
        self.rule_evaluator = RuleEvaluationService(
            self.rule_config,
            zones=self.zone_repository.list_zones(),
        )

    def evaluate_session(self, session_id: str) -> EventGenerationSummary:
        """Evaluate all frames and detections for a single monitoring session."""
        self.db_repository.initialize()
        session = self.db_repository.get_session(session_id)
        telemetry_rows = self.db_repository.get_telemetry_by_session(session_id)
        is_real_telemetry = (
            session is not None
            and not session.is_simulated
            and any(not t.is_simulated for t in telemetry_rows)
        )
        zone_source = "Real" if is_real_telemetry else "Simulated"

        frames = self.db_repository.get_frames_by_session(session_id, limit=500)
        composites: list[FrameWithDetections] = []
        for frame in frames:
            dets = self.db_repository.get_detections_by_frame(frame.frame_id)
            composites.append(FrameWithDetections(frame=frame, detections=dets))

        generated = self.rule_evaluator.evaluate_session(
            session_id, composites, zone_source=zone_source  # type: ignore[arg-type]
        )
        inserted, skipped = self.event_repository.upsert_events(generated)
        return EventGenerationSummary(
            sessions_evaluated=1,
            frames_inspected=len(composites),
            events_generated=len(generated),
            events_inserted=inserted,
            duplicates_skipped=skipped,
            events=tuple(generated),
        )

    def evaluate_all_sessions(self) -> EventGenerationSummary:
        """Evaluate all monitoring sessions currently stored in SQLite."""
        self.db_repository.initialize()
        sessions = self.db_repository.list_sessions()
        total_frames = 0
        all_events: list[SecurityEventRecord] = []
        total_inserted = 0
        total_skipped = 0

        for session in sessions:
            res = self.evaluate_session(session.session_id)
            total_frames += res.frames_inspected
            all_events.extend(res.events)
            total_inserted += res.events_inserted
            total_skipped += res.duplicates_skipped

        return EventGenerationSummary(
            sessions_evaluated=len(sessions),
            frames_inspected=total_frames,
            events_generated=len(all_events),
            events_inserted=total_inserted,
            duplicates_skipped=total_skipped,
            events=tuple(all_events),
        )
