"""Phase 6 pytest suite for SQLiteEvidenceRetriever, GroundedSecurityAnalystAgent, and Summarizer."""

from pathlib import Path

from src.agent.analyst import GroundedSecurityAnalystAgent
from src.agent.retriever import EvidenceQuery, SQLiteEvidenceRetriever
from src.config import AppConfig
from src.database.models import FrameRecord, MonitoringSession, ObjectDetection
from src.database.repository import SQLiteRepository
from src.events.models import SecurityRuleConfig
from src.events.service import EventGenerationService
from src.summarization.summarizer import SQLitePatrolSummarizer


def _seed_two_sessions(tmp_path: Path) -> SQLiteRepository:
    repo = SQLiteRepository(tmp_path / "phase6.db")
    repo.initialize()

    repo.create_session(
        MonitoringSession(
            session_id="sess-1",
            drone_id="DRONE-01",
            name="Morning Patrol",
            source_type="video_file",
            status="completed",
            started_at="2026-11-29T09:00:00Z",
            is_simulated=True,
            created_at="2026-11-29T09:00:00Z",
        )
    )
    repo.create_session(
        MonitoringSession(
            session_id="sess-2",
            drone_id="DRONE-02",
            name="Night Patrol",
            source_type="video_file",
            status="completed",
            started_at="2026-11-29T23:00:00Z",
            is_simulated=True,
            created_at="2026-11-29T23:00:00Z",
        )
    )

    repo.insert_frame_with_detections(
        FrameRecord(
            frame_id="s1-f1",
            session_id="sess-1",
            frame_number=1,
            timestamp="2026-11-29T09:05:00Z",
            drone_id="DRONE-01",
            latitude=37.7749,
            longitude=-122.4194,
            altitude=35.0,
            zone="Main Gate",
            processing_status="completed",
            created_at="2026-11-29T09:05:01Z",
        ),
        [
            ObjectDetection(
                detection_id="s1-d1",
                frame_id="s1-f1",
                object_label="truck",
                confidence=0.88,
                bbox=(10.0, 20.0, 200.0, 180.0),
                attributes={"uncertain": False},
                model_name="yolov8n.pt",
                created_at="2026-11-29T09:05:01Z",
            ),
            ObjectDetection(
                detection_id="s1-d2",
                frame_id="s1-f1",
                object_label="person",
                confidence=0.28,
                bbox=(210.0, 30.0, 250.0, 140.0),
                attributes={"uncertain": True},
                model_name="yolov8n.pt",
                created_at="2026-11-29T09:05:01Z",
            ),
        ],
    )

    repo.insert_frame_with_detections(
        FrameRecord(
            frame_id="s2-f1",
            session_id="sess-2",
            frame_number=1,
            timestamp="2026-11-29T23:15:00Z",
            drone_id="DRONE-02",
            latitude=37.7752,
            longitude=-122.4188,
            altitude=32.0,
            zone="Warehouse",
            processing_status="completed",
            created_at="2026-11-29T23:15:01Z",
        ),
        [
            ObjectDetection(
                detection_id="s2-d1",
                frame_id="s2-f1",
                object_label="person",
                confidence=0.91,
                bbox=(50.0, 40.0, 110.0, 180.0),
                attributes={"uncertain": False},
                model_name="yolov8n.pt",
                created_at="2026-11-29T23:15:01Z",
            )
        ],
    )

    EventGenerationService(
        repo,
        SecurityRuleConfig(
            restricted_zones=("Main Gate", "Warehouse"),
            person_confidence_threshold=0.50,
            vehicle_confidence_threshold=0.50,
            operating_hours_start="06:00",
            operating_hours_end="20:00",
        ),
    ).evaluate_all_sessions()
    return repo


def test_evidence_retriever_filters(tmp_path: Path) -> None:
    """SQLiteEvidenceRetriever supports session, time, object, zone, and event filters."""
    repo = _seed_two_sessions(tmp_path)
    retriever = SQLiteEvidenceRetriever(repo)

    by_session = retriever.retrieve(EvidenceQuery(session_id="sess-1"))
    assert [f.frame_id for f in by_session.frames] == ["s1-f1"]
    assert by_session.total_confident_detections == 1
    assert by_session.total_uncertain_detections == 1
    assert by_session.has_simulated_telemetry is True

    by_time = retriever.retrieve(
        EvidenceQuery(
            start_timestamp="2026-11-29T22:00:00Z",
            end_timestamp="2026-11-29T23:59:59Z",
        )
    )
    assert [f.frame_id for f in by_time.frames] == ["s2-f1"]

    by_object = retriever.retrieve(EvidenceQuery(object_label="truck"))
    assert [f.frame_id for f in by_object.frames] == ["s1-f1"]

    by_zone = retriever.retrieve(EvidenceQuery(zone="Warehouse"))
    assert [f.frame_id for f in by_zone.frames] == ["s2-f1"]

    by_severity = retriever.retrieve(EvidenceQuery(severity="HIGH"))
    assert len(by_severity.events) >= 1
    assert all(e.severity == "HIGH" for e in by_severity.events)


def test_agent_offline_fallback_grounding_and_empty_handling(tmp_path: Path) -> None:
    """Offline fallback cites real IDs, discloses simulated telemetry, and handles empty queries."""
    repo = _seed_two_sessions(tmp_path)
    cfg = AppConfig(sqlite_db_path=tmp_path / "phase6.db", llm_provider="offline")
    agent = GroundedSecurityAnalystAgent(repo, config=cfg, llm_client=None)

    resp_trucks = agent.ask("Show all truck detections.")
    assert resp_trucks.mode == "offline_fallback"
    assert "s1-f1" in resp_trucks.referenced_frame_ids
    assert "s1-f1" in resp_trucks.answer
    assert "simulated telemetry" in resp_trucks.answer.lower()

    resp_empty = agent.ask("Show all bicycle detections.")
    assert resp_empty.referenced_frame_ids == ()
    assert "insufficient evidence" in resp_empty.answer.lower()


def test_agent_llm_mode_with_mock_and_error_fallback(tmp_path: Path) -> None:
    """LLM mode uses retrieved evidence and falls back cleanly if the LLM errors."""
    repo = _seed_two_sessions(tmp_path)

    class _MockLLM:
        model_name = "mock-gpt-4o-mini"

        def generate(self, system_prompt: str, user_prompt: str) -> str:
            assert "s2-f1" in user_prompt
            return "Grounded LLM summary: Person detected at Warehouse (frame s2-f1)."

    agent = GroundedSecurityAnalystAgent(repo, llm_client=_MockLLM())
    resp = agent.ask("Were any people detected in Warehouse?")
    assert resp.mode == "llm"
    assert resp.model_used == "mock-gpt-4o-mini"
    assert "s2-f1" in resp.referenced_frame_ids
    assert "s2-f1" in resp.answer

    class _BrokenLLM:
        model_name = "broken-llm"

        def generate(self, system_prompt: str, user_prompt: str) -> str:
            raise ConnectionError("Simulated offline network")

    broken_agent = GroundedSecurityAnalystAgent(repo, llm_client=_BrokenLLM())
    fallback_resp = broken_agent.ask("Show all truck detections.")
    assert fallback_resp.mode == "offline_fallback"
    assert fallback_resp.fallback_reason is not None
    assert "s1-f1" in fallback_resp.referenced_frame_ids


def test_patrol_and_multi_session_summarizer(tmp_path: Path) -> None:
    """Summarizer accurately counts confident vs uncertain detections and handles empty sessions."""
    repo = _seed_two_sessions(tmp_path)
    summarizer = SQLitePatrolSummarizer(repo)

    s1 = summarizer.summarize_patrol("sess-1")
    assert s1.total_frames == 1
    assert s1.confident_detections == 1
    assert s1.uncertain_detections == 1
    assert s1.object_counts == {"truck": 1}  # uncertain person excluded
    assert s1.has_simulated_telemetry is True
    assert any("simulated telemetry" in lim.lower() for lim in s1.limitations)

    multi = summarizer.summarize_multiple()
    assert multi.total_frames == 2
    assert multi.confident_detections == 2
    assert multi.uncertain_detections == 1
    assert multi.object_counts == {"person": 1, "truck": 1}
    assert multi.total_events >= 2

    missing = summarizer.summarize_patrol("nonexistent-session")
    assert missing.total_frames == 0
    assert "No monitoring session found" in missing.overview
