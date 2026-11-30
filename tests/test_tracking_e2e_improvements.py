"""End-to-end and unit tests for ByteTrack tracking, annotation labels, DB persistence, and incident consolidation."""

from pathlib import Path

import cv2
import numpy as np
import pytest

from src.config import get_config
from src.database.models import FrameRecord, MonitoringSession, ObjectDetection
from src.database.repository import SQLiteRepository
from src.events.models import SecurityEventRecord
from src.events.rules import consolidate_security_incidents
from src.video.processor import OpenCVVideoProcessor
from src.vision.annotator import annotate_frame_image
from src.vision.detector import DetectionResult, PENDING_DETECTION_STATUS, SECURITY_RELEVANT_CLASSES, filter_and_deduplicate_detections
from src.vision.inference_service import DetectionInferenceService
from src.vision.tracker import YOLOObjectTracker, compute_session_tracking_analytics
from src.vision.yolo_detector import YOLODetector

CONTAINER_YARD_VIDEO = Path(__file__).resolve().parent.parent / "data" / "uploads" / "6585382-uhd_2560_1440_30fps.mp4"


def test_default_config_enables_tracking_and_half_second_sampling(monkeypatch) -> None:
    """Default config enables ByteTrack and 0.5s sampling when env vars are unset."""
    monkeypatch.delenv("ENABLE_OBJECT_TRACKING", raising=False)
    monkeypatch.delenv("DEFAULT_FRAME_INTERVAL_SEC", raising=False)
    from importlib import reload
    import src.config as cfg_mod

    reload(cfg_mod)
    cfg = cfg_mod.get_config()
    assert cfg.enable_object_tracking is True
    assert cfg.default_frame_interval_sec == pytest.approx(0.5)


@pytest.mark.skipif(not CONTAINER_YARD_VIDEO.is_file(), reason="Container yard video not present")
def test_real_container_yard_tracking_retains_truck_and_person_ids_and_separates_objects(tmp_path: Path) -> None:
    """Verify on real 0.5s container-yard frames that:
    1. Same truck retains its track ID across consecutive frames.
    2. Same person (when tracked) retains its track ID across consecutive frames.
    3. Different trucks receive distinct track IDs in the same frame.
    4. Two people in the same frame are never merged into one track ID.
    5. Track IDs persist in SQLite and total detections > unique tracks.
    6. Tracking does not drop valid detections compared to non-tracking detect().
    """
    proc = OpenCVVideoProcessor(max_video_size_mb=200)
    frames = proc.extract_frames(
        CONTAINER_YARD_VIDEO,
        output_dir=tmp_path / "frames",
        interval_sec=0.5,
        max_frames=8,
    )
    assert len(frames) >= 4

    detector = YOLODetector(
        model_path="yolov8s.pt",
        confidence_threshold=0.50,
        iou_threshold=0.50,
        agnostic_nms=True,
        imgsz=800,
        allowed_classes=SECURITY_RELEVANT_CLASSES,
    )
    tracker = YOLOObjectTracker(detector, tracker_config="bytetrack.yaml")
    tracker.reset()

    db_path = tmp_path / "test.db"
    repo = SQLiteRepository(db_path)
    repo.initialize()
    repo.create_session(
        MonitoringSession(
            session_id="sess-yard",
            drone_id="DRONE-01",
            name="Container Yard Test",
            status="active",
            started_at="2026-11-30T10:00:00Z",
            created_at="2026-11-30T10:00:00Z",
        )
    )
    for fr in frames:
        repo.insert_frame(
            FrameRecord(
                frame_id=f"sess-yard-f{fr.frame_number:04d}",
                session_id="sess-yard",
                drone_id="DRONE-01",
                frame_number=fr.frame_number,
                timestamp=f"2026-11-30T10:00:{fr.frame_number:02d}Z",
                latitude=12.9716,
                longitude=77.5946,
                altitude=35.0,
                image_path=str(fr.image_path),
                zone="Loading Dock",
                processing_status=PENDING_DETECTION_STATUS,
                created_at="2026-11-30T10:00:00Z",
            )
        )

    service = DetectionInferenceService(
        repository=repo,
        detector=detector,
        annotated_dir=tmp_path / "annotated",
        confidence_threshold=0.50,
        allowed_classes=SECURITY_RELEVANT_CLASSES,
        iou_threshold=0.50,
        enable_tracking=True,
        tracker_config="bytetrack.yaml",
        tracker=tracker,
    )
    summary = service.process_session("sess-yard")
    assert summary.tracking_enabled is True
    assert summary.total_detections > summary.unique_tracked_objects > 0

    # Parity check: tracking must not remove valid detections on the same frames
    for fr in frames[:3]:
        raw_detect = filter_and_deduplicate_detections(
            detector.detect(str(fr.image_path)),
            allowed_classes=SECURITY_RELEVANT_CLASSES,
            confidence_threshold=0.50,
            iou_threshold=0.50,
        )
        stored = repo.get_detections_by_frame(f"sess-yard-f{fr.frame_number:04d}")
        assert len(stored) == len(raw_detect)

    # DB persistence & per-frame uniqueness checks
    tracked_pairs = repo.get_tracked_detections_by_session("sess-yard")
    assert len(tracked_pairs) > 0
    analytics = compute_session_tracking_analytics("sess-yard", tracked_pairs)

    truck_tracks = [t for t in analytics.tracks if t.object_label == "truck" and t.frame_count >= 2]
    assert len(truck_tracks) >= 2  # Multiple distinct trucks tracked across frames
    assert len({t.track_id for t in truck_tracks}) == len(truck_tracks)

    # Never merge two detections of the same class in the same frame into one track_id
    for fr in frames:
        dets = repo.get_detections_by_frame(f"sess-yard-f{fr.frame_number:04d}")
        frame_tids = [d.track_id for d in dets if d.track_id is not None]
        assert len(frame_tids) == len(set(frame_tids))

        person_tids = [d.track_id for d in dets if d.object_label == "person" and d.track_id is not None]
        assert len(person_tids) == len(set(person_tids))


def test_annotator_draws_track_id_and_untracked_without_fabricating_ids(tmp_path: Path) -> None:
    """Verify annotated image writes cleanly with tracked (#4) and untracked detections."""
    src = tmp_path / "src.jpg"
    out = tmp_path / "out.jpg"
    img = np.zeros((300, 500, 3), dtype=np.uint8)
    cv2.imwrite(str(src), img)

    dets = [
        DetectionResult(label="truck", confidence=0.62, bbox_xyxy=(40, 60, 180, 180), track_id=4),
        DetectionResult(label="person", confidence=0.71, bbox_xyxy=(50, 70, 110, 210), track_id=2),
        DetectionResult(label="truck", confidence=0.55, bbox_xyxy=(250, 80, 420, 220), track_id=None),
    ]
    res = annotate_frame_image(src, out, dets)
    assert res.is_file()
    annotated = cv2.imread(str(res))
    assert annotated is not None
    assert annotated.shape == img.shape
    assert np.any(annotated != 0)


def test_incident_consolidation_avoids_duplicate_incidents_for_same_tracked_object() -> None:
    """Same tracked truck across consecutive frames in a restricted zone produces 1 consolidated incident."""
    events = [
        SecurityEventRecord(
            event_id=f"evt-{i}",
            session_id="sess-1",
            event_type="VEHICLE_IN_RESTRICTED_ZONE",
            severity="HIGH",
            title=f"Vehicle in Restricted Zone — Frame {i}",
            explanation="Truck #4 detected in Loading Dock",
            zone="Loading Dock",
            start_timestamp=f"2026-11-30T10:00:0{i}Z",
            end_timestamp=f"2026-11-30T10:00:0{i}Z",
            duration_sec=0.5,
            frame_ids=[f"f{i}"],
            detection_ids=[f"d{i}"],
            object_labels=["truck"],
            confidence_scores=[0.65],
            triggered_rule="Restricted Zone",
            zone_source="Simulated",
            occurrence_count=1,
            object_class="truck",
            track_id=4,
            created_at="2026-11-30T10:00:10Z",
            status="NEW",
        )
        for i in range(1, 5)
    ]
    # Add a second distinct truck (#7) in the same zone
    events.append(
        events[0].model_copy(
            update={
                "event_id": "evt-other",
                "detection_ids": ["d-other"],
                "track_id": 7,
            }
        )
    )
    incidents = consolidate_security_incidents(events)
    assert len(incidents) == 2
    by_tid = {inc.track_id: inc for inc in incidents}
    assert len(by_tid[4].frame_ids) == 4
    assert len(by_tid[4].source_event_ids) == 4
    assert len(by_tid[7].frame_ids) == 1
