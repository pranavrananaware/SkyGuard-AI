"""Regression tests for final data consistency, track ID scoping, and AI Analyst completeness."""

from pathlib import Path
from unittest.mock import MagicMock, patch

from src.agent.analyst import GeminiLLMClient, GroundedSecurityAnalystAgent
from src.database.models import FrameRecord, MonitoringSession, ObjectDetection
from src.database.repository import SQLiteRepository
from src.events.repository import SecurityEventRepository
from src.indexing.aggregation import SessionAnalyticsService
from src.summarization.summarizer import SQLitePatrolSummarizer


def _seed_session_with_mixed_classes(repo: SQLiteRepository, session_id: str, is_simulated: bool = True) -> None:
    repo.create_session(
        MonitoringSession(
            session_id=session_id,
            drone_id="DRONE-01",
            name=f"Test {session_id}",
            source_type="video_file",
            status="completed",
            started_at="2026-11-30T10:00:00Z",
            ended_at="2026-11-30T10:01:00Z",
            is_simulated=is_simulated,
            created_at="2026-11-30T10:00:00Z",
        )
    )
    f1 = FrameRecord(
        frame_id=f"{session_id}-f0001",
        session_id=session_id,
        frame_number=1,
        timestamp="2026-11-30T10:00:00Z",
        image_path=None,
        drone_id="DRONE-01",
        latitude=0.0,
        longitude=0.0,
        altitude=10.0,
        zone="Unknown / Not Configured",
        processing_status="completed",
        created_at="2026-11-30T10:00:00Z",
    )
    f2 = FrameRecord(
        frame_id=f"{session_id}-f0002",
        session_id=session_id,
        frame_number=2,
        timestamp="2026-11-30T10:00:01Z",
        image_path=None,
        drone_id="DRONE-01",
        latitude=0.0,
        longitude=0.0,
        altitude=10.0,
        zone="Unknown / Not Configured",
        processing_status="completed",
        created_at="2026-11-30T10:00:01Z",
    )
    repo.insert_frame(f1)
    repo.insert_frame(f2)

    # Track #1 flickers between person (2x) and motorcycle (1x) -> dominant class is person, 1 unique object
    # Untracked handbag (non-security) -> separated as untracked, counted in total_frame_detections
    repo.insert_detections(f1.frame_id, [
        ObjectDetection(
            detection_id=f"{session_id}-d1",
            frame_id=f1.frame_id,
            object_label="person",
            confidence=0.90,
            track_id=1,
            created_at="2026-11-30T10:00:00Z",
        ),
        ObjectDetection(
            detection_id=f"{session_id}-d2",
            frame_id=f1.frame_id,
            object_label="handbag",
            confidence=0.65,
            track_id=None,
            created_at="2026-11-30T10:00:00Z",
        ),
    ])
    repo.insert_detections(f2.frame_id, [
        ObjectDetection(
            detection_id=f"{session_id}-d3",
            frame_id=f2.frame_id,
            object_label="person",
            confidence=0.88,
            track_id=1,
            created_at="2026-11-30T10:00:01Z",
        ),
        ObjectDetection(
            detection_id=f"{session_id}-d4",
            frame_id=f2.frame_id,
            object_label="motorcycle",
            confidence=0.72,
            track_id=1,
            created_at="2026-11-30T10:00:01Z",
        ),
    ])


def test_consistent_counts_and_track_class_consistency(tmp_path: Path) -> None:
    """Overview narrative, aggregation KPIs, and class_breakdown must agree on unique & total counts."""
    repo = SQLiteRepository(tmp_path / "test.db")
    repo.initialize()
    _seed_session_with_mixed_classes(repo, "sess-1", is_simulated=True)

    analytics = SessionAnalyticsService(repo)
    agg = analytics.aggregate_session("sess-1")
    assert agg is not None
    assert agg.total_frame_detections == 4
    assert agg.unique_tracked_objects == 1
    assert agg.untracked_detections == 1
    # Sum of per-class unique_tracked_objects must equal agg.unique_tracked_objects
    assert sum(cb.unique_tracked_objects for cb in agg.class_breakdown) == agg.unique_tracked_objects

    summarizer = SQLitePatrolSummarizer(repo, SecurityEventRepository(repo), security_classes_only=True)
    summary = summarizer.summarize_patrol("sess-1")
    assert summary.unique_tracked_objects == agg.unique_tracked_objects == 1
    assert "1 unique tracked object(s)" in summary.overview
    assert "4 confident frame detection(s)" in summary.overview
    assert "1 untracked detection(s)" in summary.overview
    assert "3 security-relevant" in summary.overview
    assert "1 other" in summary.overview


def test_track_ids_scoped_by_session(tmp_path: Path) -> None:
    """Same track_id in two different sessions must count as 2 unique objects globally."""
    repo = SQLiteRepository(tmp_path / "test.db")
    repo.initialize()
    _seed_session_with_mixed_classes(repo, "sess-a", is_simulated=True)
    _seed_session_with_mixed_classes(repo, "sess-b", is_simulated=False)

    analytics = SessionAnalyticsService(repo)
    global_agg = analytics.aggregate_sessions(["sess-a", "sess-b"])
    assert global_agg.videos_analyzed == 2
    assert global_agg.unique_tracked_objects == 2
    assert global_agg.total_frame_detections == 8
    assert global_agg.untracked_detections == 2


def test_gemini_llm_truncation_notice() -> None:
    """GeminiLLMClient must append a clear notice when finishReason is MAX_TOKENS."""
    client = GeminiLLMClient(api_key="AIzaDummyKeyForTest123456")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "candidates": [
            {
                "content": {"parts": [{"text": "1. Incident A\n2. Incident B"}]},
                "finishReason": "MAX_TOKENS",
            }
        ]
    }
    with patch("src.agent.analyst.requests.post", return_value=mock_resp):
        out = client.generate("sys", "user")
    assert "Incident A" in out
    assert "truncated at the output limit" in out


def test_analyst_offline_simulated_vs_real_telemetry(tmp_path: Path) -> None:
    """Offline analyst must clearly label simulated telemetry and not claim verified intrusions."""
    repo = SQLiteRepository(tmp_path / "test.db")
    repo.initialize()
    _seed_session_with_mixed_classes(repo, "sess-sim", is_simulated=True)

    agent = GroundedSecurityAnalystAgent(repo, llm_client=None)
    resp = agent.ask("What people were detected?")
    assert "simulated" in resp.answer.lower()
