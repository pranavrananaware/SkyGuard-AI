"""Tests for real-time incremental frame callbacks and dynamic object cards."""

from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

from src.dashboard.video_ingestion import build_dynamic_object_cards
from src.database.models import FrameRecord, MonitoringSession
from src.database.repository import SQLiteRepository
from src.vision.detector import SECURITY_RELEVANT_CLASSES, DetectionResult
from src.vision.inference_service import DetectionInferenceService, FrameInferenceProgress
from src.vision.tracker import YOLOObjectTracker
from src.vision.yolo_detector import YOLODetector


def _write_img(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = np.zeros((160, 240, 3), dtype=np.uint8)
    assert cv2.imwrite(str(path), img)
    return path


def test_build_dynamic_object_cards_no_hardcoding_and_fallback_icon() -> None:
    """Cards are built strictly from detected classes, including unseen classes with fallback icon."""
    assert build_dynamic_object_cards({}) == []
    assert build_dynamic_object_cards({"car": 0, "person": 0}) == []

    cards = build_dynamic_object_cards(
        {"car": 5, "forklift": 2, "person": 3, "bus": 0}
    )
    assert [c["label"] for c in cards] == ["car", "person", "forklift"]
    assert [c["count"] for c in cards] == [5, 3, 2]
    assert cards[0]["icon"] == "🚗"
    assert cards[2]["icon"] == "📦"  # fallback for unseen class
    assert cards[2]["display_name"] == "Forklift"


def test_incremental_frame_callback_tracking_on_off_empty_and_failure(tmp_path: Path) -> None:
    """frame_callback emits genuine per-frame updates for new classes, empty frames, and failures."""
    repo = SQLiteRepository(tmp_path / "rt.db")
    repo.initialize()
    repo.create_session(
        MonitoringSession(
            session_id="sess-rt",
            drone_id="DRONE-01",
            name="Realtime Test",
            source_type="video_file",
            status="completed",
            started_at="2026-11-30T01:30:00Z",
            is_simulated=True,
            created_at="2026-11-30T01:30:00Z",
        )
    )
    for idx in range(1, 5):
        # Frame 4 intentionally has missing image_path to test failed state
        img_path = str(_write_img(tmp_path / f"f{idx}.jpg")) if idx < 4 else str(tmp_path / "missing.jpg")
        repo.insert_frame(
            FrameRecord(
                frame_id=f"rt-f{idx}",
                session_id="sess-rt",
                frame_number=idx,
                timestamp=f"2026-11-30T01:30:{idx * 2:02d}Z",
                image_path=img_path,
                drone_id="DRONE-01",
                latitude=37.7749,
                longitude=-122.4194,
                altitude=35.0,
                zone="Main Gate",
                processing_status="pending_detection",
                created_at="2026-11-30T01:30:00Z",
            )
        )

    class _SeqDetector:
        model_name = "mock-yolo"

        def detect(self, frame_path: str, confidence_threshold: float | None = None):
            if "f1" in frame_path:
                return [
                    DetectionResult("car", 0.85, (10, 10, 50, 50)),
                    DetectionResult("car", 0.75, (60, 10, 100, 50)),
                ]
            if "f2" in frame_path:
                # New class 'bus' appears
                return [
                    DetectionResult("car", 0.80, (10, 10, 50, 50)),
                    DetectionResult("bus", 0.70, (110, 10, 200, 90)),
                ]
            if "f3" in frame_path:
                # Frame with no detections
                return []
            raise FileNotFoundError("Missing frame")

    snapshots: list[FrameInferenceProgress] = []
    svc = DetectionInferenceService(
        repository=repo,
        detector=_SeqDetector(),
        annotated_dir=tmp_path / "ann",
        confidence_threshold=0.50,
        allowed_classes=SECURITY_RELEVANT_CLASSES,
    )
    summary = svc.process_session("sess-rt", frame_callback=snapshots.append)

    assert len(snapshots) == 4
    # Frame 1: 2 cars
    assert snapshots[0].frame_number == 1
    assert snapshots[0].cumulative_class_counts == {"car": 2}
    assert snapshots[0].cumulative_total_detections == 2
    # Frame 2: 3 cars, 1 bus (new class added incrementally)
    assert snapshots[1].frame_number == 2
    assert snapshots[1].cumulative_class_counts == {"bus": 1, "car": 3}
    assert snapshots[1].cumulative_total_detections == 4
    # Frame 3: 0 new detections, counts preserved
    assert snapshots[2].frame_detections == ()
    assert snapshots[2].cumulative_class_counts == {"bus": 1, "car": 3}
    # Frame 4: failure recorded without crashing
    assert snapshots[3].failed_count == 1
    assert snapshots[3].succeeded_count == 3

    assert summary.class_counts == {"bus": 1, "car": 3}
    assert summary.tracking_enabled is False
    assert summary.unique_tracked_objects == 0
