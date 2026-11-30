"""Phase 8 end-to-end security scenario tests across the complete SkyGuard AI pipeline."""

from pathlib import Path

import cv2
import numpy as np

from src.agent.analyst import GroundedSecurityAnalystAgent
from src.config import AppConfig
from src.context.zone_repository import FacilityZoneRepository
from src.database.models import FrameRecord, MonitoringSession, ObjectDetection
from src.database.repository import SQLiteRepository
from src.events.models import SecurityRuleConfig
from src.events.rules import (
    EVENT_TYPE_PERSON_RESTRICTED,
    EVENT_TYPE_POSSIBLE_LOITERING,
    EVENT_TYPE_VEHICLE_RESTRICTED,
)
from src.events.service import EventGenerationService
from src.summarization.summarizer import SQLitePatrolSummarizer
from src.video.ingestion_service import VideoIngestionService
from src.vision.detector import SECURITY_RELEVANT_CLASSES, DetectionResult
from src.vision.inference_service import DetectionInferenceService
from src.vision.vlm import FrameDescriptionService


def _create_video(path: Path, fps: float = 5.0, duration_sec: float = 4.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (320, 240)
    )
    assert writer.isOpened()
    try:
        for i in range(int(fps * duration_sec)):
            frame = np.zeros((240, 320, 3), dtype=np.uint8)
            frame[:, :, 1] = 70
            writer.write(frame)
    finally:
        writer.release()
    return path


def _make_cfg(tmp_path: Path) -> AppConfig:
    return AppConfig(
        sqlite_db_path=tmp_path / "e2e.db",
        extracted_frames_dir=tmp_path / "frames",
        uploaded_videos_dir=tmp_path / "uploads",
        annotated_frames_dir=tmp_path / "annotated",
        llm_provider="offline",
        vlm_provider="offline",
    )


def test_scenario_1_person_near_main_gate(tmp_path: Path) -> None:
    """Scenario 1: Person detected near Main Gate triggers HIGH alert and grounded explanation."""
    cfg = _make_cfg(tmp_path)
    repo = SQLiteRepository(cfg.sqlite_db_path)
    repo.initialize()
    FacilityZoneRepository(repo).seed_default_zones()

    video = _create_video(tmp_path / "gate.mp4", fps=5.0, duration_sec=2.0)
    ing = VideoIngestionService(repo, cfg).ingest_video(
        video, interval_sec=2.0, route_id="perimeter_alpha"
    )
    assert ing.status == "completed"

    class _PersonGateDetector:
        model_name = "mock-yolo"

        def detect(self, frame_path: str, confidence_threshold: float | None = None):
            return [DetectionResult("person", 0.88, (40.0, 30.0, 110.0, 190.0), class_id=0)]

    DetectionInferenceService(
        repo,
        _PersonGateDetector(),
        cfg.annotated_frames_dir,
        confidence_threshold=0.35,
        allowed_classes=SECURITY_RELEVANT_CLASSES,
    ).process_session(ing.session_id)

    class _GateVLM:
        provider_name = "mock-gemini"
        model_name = "gemini-3.5-flash-lite"

        def describe_frame(self, image_path: Path, prompt: str = "") -> str:
            return "A person is walking near the Main Gate barrier."

    FrameDescriptionService(repo, _GateVLM()).describe_session(
        ing.session_id, sample_every_n=1, max_frames=2
    )

    ev_summary = EventGenerationService(
        repo,
        SecurityRuleConfig(
            restricted_zones=("Main Gate",),
            person_confidence_threshold=0.50,
            operating_hours_start="00:00",
            operating_hours_end="00:00",
        ),
    ).evaluate_session(ing.session_id)

    assert ev_summary.events_inserted == 1
    ev = ev_summary.events[0]
    assert ev.event_type == EVENT_TYPE_PERSON_RESTRICTED
    assert ev.severity == "HIGH"
    assert ev.zone == "Main Gate"
    assert ev.zone_source == "Simulated"

    agent = GroundedSecurityAnalystAgent(repo, config=cfg)
    resp = agent.ask("Why was an alert generated near the Main Gate?")
    assert "Person in Restricted Zone" in resp.answer
    assert ev.frame_ids[0] in resp.answer
    assert "simulated telemetry" in resp.answer.lower()


def test_scenario_2_vehicle_inside_restricted_zone(tmp_path: Path) -> None:
    """Scenario 2: Vehicle in restricted zone triggers VEHICLE_IN_RESTRICTED_ZONE."""
    cfg = _make_cfg(tmp_path)
    repo = SQLiteRepository(cfg.sqlite_db_path)
    repo.initialize()

    video = _create_video(tmp_path / "fence.mp4", fps=5.0, duration_sec=2.0)
    ing = VideoIngestionService(repo, cfg).ingest_video(
        video, interval_sec=2.0, route_id="perimeter_bravo"
    )

    class _CarDetector:
        model_name = "mock-yolo"

        def detect(self, frame_path: str, confidence_threshold: float | None = None):
            return [DetectionResult("car", 0.79, (50.0, 60.0, 220.0, 180.0), class_id=2)]

    DetectionInferenceService(
        repo, _CarDetector(), cfg.annotated_frames_dir, confidence_threshold=0.35
    ).process_session(ing.session_id)

    ev_summary = EventGenerationService(
        repo,
        SecurityRuleConfig(
            restricted_zones=("North Fence",),
            vehicle_confidence_threshold=0.50,
            operating_hours_start="00:00",
            operating_hours_end="00:00",
        ),
    ).evaluate_session(ing.session_id)

    assert ev_summary.events_inserted == 1
    ev = ev_summary.events[0]
    assert ev.event_type == EVENT_TYPE_VEHICLE_RESTRICTED
    assert ev.object_labels == ["car"]
    assert ev.zone_source == "Simulated"
    assert "does not verify a real-world restricted-zone intrusion" in ev.explanation


def test_scenario_3_truck_near_warehouse_and_uncertain_safety(tmp_path: Path) -> None:
    """Scenario 3: Confident truck at Warehouse triggers alert; uncertain truck does not."""
    cfg = _make_cfg(tmp_path)
    repo = SQLiteRepository(cfg.sqlite_db_path)
    repo.initialize()
    repo.create_session(
        MonitoringSession(
            session_id="sess-wh",
            drone_id="DRONE-01",
            name="Warehouse Truck Test",
            source_type="video_file",
            status="completed",
            started_at="2026-11-29T10:00:00Z",
            is_simulated=True,
            created_at="2026-11-29T10:00:00Z",
        )
    )
    repo.insert_frame_with_detections(
        FrameRecord(
            frame_id="wh-f1",
            session_id="sess-wh",
            frame_number=1,
            timestamp="2026-11-29T10:00:00Z",
            drone_id="DRONE-01",
            latitude=37.7752,
            longitude=-122.4188,
            altitude=35.0,
            zone="Warehouse",
            processing_status="completed",
            created_at="2026-11-29T10:00:00Z",
        ),
        [
            ObjectDetection(
                detection_id="wh-d1",
                frame_id="wh-f1",
                object_label="truck",
                confidence=0.82,
                bbox=(10.0, 20.0, 180.0, 150.0),
                attributes={"uncertain": False},
                created_at="2026-11-29T10:00:00Z",
            )
        ],
    )
    repo.insert_frame_with_detections(
        FrameRecord(
            frame_id="wh-f2",
            session_id="sess-wh",
            frame_number=2,
            timestamp="2026-11-29T10:00:10Z",
            drone_id="DRONE-01",
            latitude=37.7752,
            longitude=-122.4188,
            altitude=35.0,
            zone="Warehouse",
            processing_status="completed",
            created_at="2026-11-29T10:00:10Z",
        ),
        [
            ObjectDetection(
                detection_id="wh-d2",
                frame_id="wh-f2",
                object_label="truck",
                confidence=0.30,
                bbox=(15.0, 25.0, 175.0, 145.0),
                attributes={"uncertain": True},
                created_at="2026-11-29T10:00:10Z",
            )
        ],
    )

    ev_summary = EventGenerationService(
        repo,
        SecurityRuleConfig(
            restricted_zones=("Warehouse",),
            vehicle_confidence_threshold=0.50,
            operating_hours_start="00:00",
            operating_hours_end="00:00",
        ),
    ).evaluate_session("sess-wh")

    assert ev_summary.events_inserted == 1
    assert ev_summary.events[0].frame_ids == ["wh-f1"]
    assert ev_summary.events[0].event_type == EVENT_TYPE_VEHICLE_RESTRICTED


def test_scenario_4_repeated_person_loitering(tmp_path: Path) -> None:
    """Scenario 4: Repeated person presence across frames triggers POSSIBLE_LOITERING."""
    cfg = _make_cfg(tmp_path)
    repo = SQLiteRepository(cfg.sqlite_db_path)
    repo.initialize()
    repo.create_session(
        MonitoringSession(
            session_id="sess-loiter",
            drone_id="DRONE-01",
            name="Loitering Patrol",
            source_type="video_file",
            status="completed",
            started_at="2026-11-29T11:00:00Z",
            is_simulated=True,
            created_at="2026-11-29T11:00:00Z",
        )
    )
    for idx, ts in enumerate(
        ("2026-11-29T11:00:00Z", "2026-11-29T11:00:12Z", "2026-11-29T11:00:25Z"),
        start=1,
    ):
        fid = f"l-f{idx}"
        repo.insert_frame_with_detections(
            FrameRecord(
                frame_id=fid,
                session_id="sess-loiter",
                frame_number=idx,
                timestamp=ts,
                drone_id="DRONE-01",
                latitude=37.7746,
                longitude=-122.4183,
                altitude=35.0,
                zone="Parking Area",
                processing_status="completed",
                created_at=ts,
            ),
            [
                ObjectDetection(
                    detection_id=f"l-d{idx}",
                    frame_id=fid,
                    object_label="person",
                    confidence=0.78,
                    bbox=(30.0, 30.0, 90.0, 170.0),
                    attributes={"uncertain": False},
                    created_at=ts,
                )
            ],
        )

    ev_summary = EventGenerationService(
        repo,
        SecurityRuleConfig(
            restricted_zones=("Main Gate",),  # Parking Area is non-restricted -> MEDIUM loitering
            loitering_min_observations=3,
            loitering_min_duration_sec=20.0,
            operating_hours_start="00:00",
            operating_hours_end="00:00",
        ),
    ).evaluate_session("sess-loiter")

    loiter_events = [e for e in ev_summary.events if e.event_type == EVENT_TYPE_POSSIBLE_LOITERING]
    assert len(loiter_events) == 1
    assert loiter_events[0].severity == "MEDIUM"
    assert loiter_events[0].frame_ids == ["l-f1", "l-f2", "l-f3"]
    assert "do not establish individual identity" in loiter_events[0].explanation


def test_scenario_5_multiple_events_patrol_report(tmp_path: Path) -> None:
    """Scenario 5: Multiple security events are accurately aggregated into a patrol report."""
    cfg = _make_cfg(tmp_path)
    repo = SQLiteRepository(cfg.sqlite_db_path)
    repo.initialize()
    repo.create_session(
        MonitoringSession(
            session_id="sess-report",
            drone_id="DRONE-01",
            name="Multi-Event Shift",
            source_type="video_file",
            status="completed",
            started_at="2026-11-29T23:00:00Z",
            is_simulated=True,
            created_at="2026-11-29T23:00:00Z",
        )
    )
    repo.insert_frame_with_detections(
        FrameRecord(
            frame_id="r-f1",
            session_id="sess-report",
            frame_number=1,
            timestamp="2026-11-29T23:05:00Z",
            drone_id="DRONE-01",
            latitude=37.7749,
            longitude=-122.4194,
            altitude=35.0,
            zone="Main Gate",
            processing_status="completed",
            created_at="2026-11-29T23:05:00Z",
        ),
        [
            ObjectDetection(
                detection_id="r-d1",
                frame_id="r-f1",
                object_label="person",
                confidence=0.90,
                attributes={"uncertain": False},
                created_at="2026-11-29T23:05:00Z",
            ),
            ObjectDetection(
                detection_id="r-d2",
                frame_id="r-f1",
                object_label="truck",
                confidence=0.84,
                attributes={"uncertain": False},
                created_at="2026-11-29T23:05:00Z",
            ),
        ],
    )

    EventGenerationService(
        repo,
        SecurityRuleConfig(
            restricted_zones=("Main Gate",),
            operating_hours_start="06:00",
            operating_hours_end="20:00",
        ),
    ).evaluate_session("sess-report")

    summary = SQLitePatrolSummarizer(repo).summarize_patrol("sess-report")
    # Triggers PERSON_IN_RESTRICTED_ZONE + VEHICLE_IN_RESTRICTED_ZONE + 2 per-class AFTER_HOURS_PRESENCE
    assert summary.total_events == 4
    assert summary.high_priority_alerts >= 2
    assert summary.confident_detections == 2
    assert summary.object_counts == {"person": 1, "truck": 1}
    assert summary.review_required_count == 4
    assert summary.has_simulated_telemetry is True
