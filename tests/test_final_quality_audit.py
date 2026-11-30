"""Final quality audit tests for search deduplication, incident grouping, class consistency, and AI grounding."""

from pathlib import Path

from src.agent.analyst import GroundedSecurityAnalystAgent
from src.agent.retriever import SQLiteEvidenceRetriever
from src.database.models import FrameRecord, MonitoringSession, ObjectDetection
from src.database.repository import SQLiteRepository
from src.events.models import SecurityEventRecord, SecurityRuleConfig
from src.events.rules import (
    EVENT_TYPE_AFTER_HOURS,
    EVENT_TYPE_VEHICLE_RESTRICTED,
    consolidate_security_incidents,
    is_within_operating_hours,
    parse_timestamp_utc,
)
from src.indexing.search import FrameSearchQuery, SQLiteFrameSearchService
from src.summarization.summarizer import SQLitePatrolSummarizer


def test_search_deduplicates_identical_detections_and_filters_security_classes(tmp_path: Path) -> None:
    """Search never returns duplicate detections in a frame and enforces security_classes_only."""
    repo = SQLiteRepository(tmp_path / "search_audit.db")
    repo.initialize()
    repo.create_session(
        MonitoringSession(
            session_id="s-aud",
            drone_id="D1",
            name="Audit",
            source_type="video_file",
            status="completed",
            started_at="2026-11-30T10:00:00Z",
            is_simulated=True,
            created_at="2026-11-30T10:00:00Z",
        )
    )
    repo.insert_frame_with_detections(
        FrameRecord(
            frame_id="f-aud-1",
            session_id="s-aud",
            frame_number=1,
            timestamp="2026-11-30T10:00:00Z",
            drone_id="D1",
            latitude=0.0,
            longitude=0.0,
            altitude=20.0,
            zone="Main Gate",
            processing_status="completed",
            created_at="2026-11-30T10:00:00Z",
        ),
        [
            ObjectDetection(
                detection_id="d1",
                frame_id="f-aud-1",
                object_label="car",
                confidence=0.82,
                bbox=(10.0, 10.0, 80.0, 60.0),
                created_at="2026-11-30T10:00:00Z",
            ),
            # Exact duplicate coordinates/confidence with different detection_id
            ObjectDetection(
                detection_id="d2",
                frame_id="f-aud-1",
                object_label="car",
                confidence=0.82,
                bbox=(10.0, 10.0, 80.0, 60.0),
                created_at="2026-11-30T10:00:00Z",
            ),
            # Genuine second car at different bbox
            ObjectDetection(
                detection_id="d3",
                frame_id="f-aud-1",
                object_label="car",
                confidence=0.82,
                bbox=(150.0, 20.0, 220.0, 70.0),
                created_at="2026-11-30T10:00:00Z",
            ),
            # Legacy non-security class
            ObjectDetection(
                detection_id="d4",
                frame_id="f-aud-1",
                object_label="boat",
                confidence=0.65,
                bbox=(300.0, 30.0, 380.0, 90.0),
                created_at="2026-11-30T10:00:00Z",
            ),
        ],
    )

    svc = SQLiteFrameSearchService(repo)
    res = svc.search_frames(FrameSearchQuery(security_classes_only=True))
    assert res.total_count == 1
    assert [d.detection_id for d in res.results[0].detections] == ["d1", "d3"]


def test_multi_rule_incident_grouping_and_track_id_switching() -> None:
    """Same tracked object triggering multiple rules groups into 1 incident; ID switch stays separate."""
    e1 = SecurityEventRecord(
        event_id="e1",
        session_id="s1",
        event_type=EVENT_TYPE_VEHICLE_RESTRICTED,
        severity="MEDIUM",
        title="Vehicle",
        explanation="x",
        zone="Main Gate",
        start_timestamp="2026-11-30T22:00:00Z",
        end_timestamp="2026-11-30T22:00:04Z",
        frame_ids=["f1", "f2"],
        detection_ids=["d1", "d2"],
        object_labels=["truck"],
        confidence_scores=[0.72, 0.84],
        triggered_rule="Vehicle in Restricted Zone",
        occurrence_count=2,
        object_class="truck",
        track_id=5,
        created_at="2026-11-30T22:00:05Z",
    )
    e2 = SecurityEventRecord(
        event_id="e2",
        session_id="s1",
        event_type=EVENT_TYPE_AFTER_HOURS,
        severity="HIGH",
        title="After hours",
        explanation="x",
        zone="Main Gate",
        start_timestamp="2026-11-30T22:00:00Z",
        end_timestamp="2026-11-30T22:00:04Z",
        frame_ids=["f1", "f2"],
        detection_ids=["d1", "d2"],
        object_labels=["truck"],
        confidence_scores=[0.72, 0.84],
        triggered_rule="After-Hours Presence",
        occurrence_count=2,
        object_class="truck",
        track_id=5,
        created_at="2026-11-30T22:00:05Z",
    )
    # Track ID switched from 5 -> 9
    e3 = e1.model_copy(update={"event_id": "e3", "track_id": 9})

    incidents = consolidate_security_incidents([e1, e2, e3])
    assert len(incidents) == 2
    assert incidents[0].track_id == 5
    assert set(incidents[0].rule_categories) == {EVENT_TYPE_VEHICLE_RESTRICTED, EVENT_TYPE_AFTER_HOURS}
    assert incidents[0].severity == "HIGH"
    assert incidents[0].confidence_min == 0.72
    assert incidents[0].confidence_max == 0.84
    assert incidents[1].track_id == 9


def test_summarizer_excludes_legacy_non_security_classes_without_altering_db(tmp_path: Path) -> None:
    """Multi-session summarizer filters to 6 security classes while preserving legacy DB rows."""
    repo = SQLiteRepository(tmp_path / "sum_audit.db")
    repo.initialize()
    repo.create_session(
        MonitoringSession(
            session_id="s-leg",
            drone_id="D1",
            name="Legacy",
            source_type="video_file",
            status="completed",
            started_at="2026-11-30T10:00:00Z",
            is_simulated=True,
            created_at="2026-11-30T10:00:00Z",
        )
    )
    repo.insert_frame_with_detections(
        FrameRecord(
            frame_id="f-leg",
            session_id="s-leg",
            frame_number=1,
            timestamp="2026-11-30T10:00:00Z",
            drone_id="D1",
            latitude=0.0,
            longitude=0.0,
            altitude=20.0,
            zone="Main Gate",
            processing_status="completed",
            created_at="2026-11-30T10:00:00Z",
        ),
        [
            ObjectDetection(
                detection_id="dl1",
                frame_id="f-leg",
                object_label="truck",
                confidence=0.80,
                created_at="2026-11-30T10:00:00Z",
            ),
            ObjectDetection(
                detection_id="dl2",
                frame_id="f-leg",
                object_label="traffic light",
                confidence=0.60,
                created_at="2026-11-30T10:00:00Z",
            ),
        ],
    )

    summary = SQLitePatrolSummarizer(repo, security_classes_only=True).summarize_multiple()
    assert summary.object_counts == {"truck": 1}
    assert any("legacy non-security detection" in lim for lim in summary.limitations)
    # Original DB record remains untouched
    assert len(repo.get_detections_by_frame("f-leg")) == 2


def test_timezone_boundary_ist_vs_utc_and_assistant_offline_grounding(tmp_path: Path) -> None:
    """Operating hours respect local timezone boundaries and AI Assistant stays grounded."""
    dt = parse_timestamp_utc("2026-11-30T08:00:00Z")
    assert dt is not None
    # 08:00 UTC is 13:30 IST (within 06:00-20:00 Asia/Kolkata)
    assert is_within_operating_hours(dt, "06:00", "20:00", "Asia/Kolkata") is True
    # 15:00 UTC is 20:30 IST (after 20:00 Asia/Kolkata)
    dt_late = parse_timestamp_utc("2026-11-30T15:00:00Z")
    assert dt_late is not None
    assert is_within_operating_hours(dt_late, "06:00", "20:00", "Asia/Kolkata") is False

    from src.config import AppConfig

    repo = SQLiteRepository(tmp_path / "ai_ground.db")
    repo.initialize()
    agent = GroundedSecurityAnalystAgent(
        db_repository=repo,
        config=AppConfig(llm_provider="offline", google_api_key=""),
        retriever=SQLiteEvidenceRetriever(repo),
        llm_client=None,
    )
    ans = agent.ask("What happened at the Main Gate?")
    assert ans.mode == "offline_fallback"
    assert "no" in ans.answer.lower() or "0" in ans.answer
