"""Tests for COCO class filtering, confidence/uncertain tagging, NMS, and rule safety."""

from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.database.models import FrameRecord, FrameWithDetections, MonitoringSession, ObjectDetection
from src.database.repository import SQLiteRepository
from src.events.models import SecurityRuleConfig
from src.events.rules import RuleEvaluationService
from src.vision.detector import (
    SECURITY_RELEVANT_CLASSES,
    DetectionResult,
    compute_box_iou,
    filter_and_deduplicate_detections,
)
from src.vision.inference_service import DetectionInferenceService
from src.vision.yolo_detector import YOLODetector


def _write_img(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = np.zeros((160, 240, 3), dtype=np.uint8)
    assert cv2.imwrite(str(path), img)
    return path


def test_coco_class_filtering_keeps_security_classes_only() -> None:
    """Only configured security classes should pass when allowed_classes is set."""
    raw = [
        DetectionResult("person", 0.85, (10, 10, 50, 90), class_id=0),
        DetectionResult("truck", 0.78, (60, 20, 150, 110), class_id=7),
        DetectionResult("train", 0.65, (160, 10, 230, 100), class_id=6),
        DetectionResult("bench", 0.55, (5, 100, 50, 150), class_id=13),
    ]
    filtered = filter_and_deduplicate_detections(
        raw,
        allowed_classes=SECURITY_RELEVANT_CLASSES,
        confidence_threshold=0.35,
    )
    assert [d.label for d in filtered] == ["person", "truck"]


def test_uncertain_detections_preserved_without_relabeling() -> None:
    """Detections in [uncertain_min, threshold) are tagged uncertain and keep original label."""
    raw = [
        DetectionResult("car", 0.72, (10, 10, 80, 70), class_id=2),
        DetectionResult("bus", 0.28, (120, 20, 200, 100), class_id=5),
        DetectionResult("person", 0.15, (210, 10, 235, 90), class_id=0),
    ]
    filtered = filter_and_deduplicate_detections(
        raw,
        allowed_classes=SECURITY_RELEVANT_CLASSES,
        confidence_threshold=0.40,
        uncertain_min_confidence=0.20,
    )
    assert len(filtered) == 2
    by_label = {d.label: d for d in filtered}
    assert by_label["car"].is_uncertain is False
    assert by_label["bus"].is_uncertain is True
    assert by_label["bus"].label == "bus"
    assert by_label["bus"].confidence == 0.28


def test_nms_suppresses_overlapping_duplicate_detections() -> None:
    """Overlapping boxes (IoU >= threshold) keep only the highest-confidence detection."""
    box_a = (10.0, 10.0, 110.0, 110.0)
    box_b = (15.0, 12.0, 112.0, 108.0)  # high overlap with box_a
    box_c = (150.0, 20.0, 220.0, 100.0)  # separate object
    assert compute_box_iou(box_a, box_b) > 0.7

    raw = [
        DetectionResult("car", 0.48, box_b, class_id=2),
        DetectionResult("truck", 0.62, box_a, class_id=7),
        DetectionResult("person", 0.80, box_c, class_id=0),
    ]
    deduped = filter_and_deduplicate_detections(
        raw,
        allowed_classes=SECURITY_RELEVANT_CLASSES,
        confidence_threshold=0.35,
        iou_threshold=0.45,
    )
    assert [d.label for d in deduped] == ["person", "truck"]
    assert deduped[1].bbox_xyxy == box_a


def test_yolo_detector_passes_nms_imgsz_and_classes(tmp_path: Path) -> None:
    """YOLODetector forwards iou, agnostic_nms, imgsz, and resolved class IDs to model.predict."""
    img = _write_img(tmp_path / "f.jpg")
    detector = YOLODetector(
        model_path="custom_aerial.pt",
        confidence_threshold=0.40,
        iou_threshold=0.45,
        agnostic_nms=True,
        imgsz=1280,
        allowed_classes=("person", "truck"),
        device="cpu",
    )
    captured_kwargs: dict[str, object] = {}

    class _FakeYOLO:
        names = {0: "person", 2: "car", 7: "truck"}

        def predict(self, **kwargs):  # type: ignore[no-untyped-def]
            captured_kwargs.update(kwargs)
            return [SimpleNamespace(names=self.names, boxes=[])]

    detector._model = _FakeYOLO()
    detector.detect(str(img))

    assert detector.model_name == "custom_aerial.pt"
    assert captured_kwargs["iou"] == 0.45
    assert captured_kwargs["agnostic_nms"] is True
    assert captured_kwargs["imgsz"] == 1280
    assert captured_kwargs["classes"] == [0, 7]


def test_inference_and_security_events_exclude_uncertain_detections(tmp_path: Path) -> None:
    """Uncertain detections are stored as uncertain=True and ignored by security rules."""
    img = _write_img(tmp_path / "frames" / "f1.jpg")
    repo = SQLiteRepository(tmp_path / "uncertain.db")
    repo.initialize()
    repo.create_session(
        MonitoringSession(
            session_id="sess-u1",
            drone_id="DRONE-01",
            name="Uncertain Test",
            source_type="video_file",
            status="completed",
            started_at="2026-11-29T10:00:00Z",
            is_simulated=True,
            created_at="2026-11-29T10:00:00Z",
        )
    )
    repo.insert_frame(
        FrameRecord(
            frame_id="f1",
            session_id="sess-u1",
            frame_number=1,
            timestamp="2026-11-29T10:00:00Z",
            image_path=str(img),
            drone_id="DRONE-01",
            latitude=37.7749,
            longitude=-122.4194,
            altitude=35.0,
            zone="Main Gate",
            processing_status="pending_detection",
            created_at="2026-11-29T10:00:00Z",
        )
    )

    class _MockDet:
        model_name = "mock-yolo"

        def detect(self, frame_path: str, confidence_threshold: float | None = None):
            return [DetectionResult("person", 0.28, (10, 10, 50, 80), class_id=0)]

    svc = DetectionInferenceService(
        repository=repo,
        detector=_MockDet(),
        annotated_dir=tmp_path / "ann",
        confidence_threshold=0.45,
        allowed_classes=SECURITY_RELEVANT_CLASSES,
        uncertain_min_confidence=0.20,
    )
    summary = svc.process_session("sess-u1")
    assert summary.total_detections == 1
    assert summary.person_count == 0  # uncertain detections not counted as confident persons

    stored_dets = repo.get_detections_by_frame("f1")
    assert len(stored_dets) == 1
    assert stored_dets[0].attributes["uncertain"] is True

    # RuleEvaluationService must ignore uncertain detections even if rule threshold is 0.10
    frame_comp = repo.get_frame_with_detections("f1")
    assert frame_comp is not None
    evaluator = RuleEvaluationService(
        SecurityRuleConfig(
            restricted_zones=("Main Gate",),
            person_confidence_threshold=0.10,
            operating_hours_start="00:00",
            operating_hours_end="00:00",
        )
    )
    assert evaluator.evaluate_session("sess-u1", [frame_comp]) == []


def test_default_thresholds_and_nms_iou() -> None:
    """Default model, resolution (800), confidence (0.50), and NMS IoU (0.50) across config, detector, and rules."""
    from src.config import AppConfig

    cfg = AppConfig()
    assert cfg.vision_model_name == "yolov8s.pt"
    assert cfg.detection_imgsz == 800
    assert cfg.detection_confidence_threshold == 0.50
    assert cfg.detection_nms_iou_threshold == 0.50

    det = YOLODetector(device="cpu")
    assert det.model_name == "yolov8s.pt"
    assert det.imgsz == 800
    assert det.confidence_threshold == 0.50
    assert det.iou_threshold == 0.50

    rule_cfg = SecurityRuleConfig()
    assert rule_cfg.person_confidence_threshold == 0.50
    assert rule_cfg.vehicle_confidence_threshold == 0.50
    assert rule_cfg.after_hours_confidence_threshold == 0.50
    assert rule_cfg.loitering_confidence_threshold == 0.50


@pytest.mark.parametrize("model_path", ["yolov8s.pt", "yolov8m.pt"])
@pytest.mark.parametrize("imgsz", [640, 800, 960])
def test_model_selection_and_resolution_settings(
    tmp_path: Path, model_path: str, imgsz: int
) -> None:
    """YOLODetector supports yolov8s.pt/yolov8m.pt and 640/800/960 resolutions without altering scores."""
    img = _write_img(tmp_path / f"f_{model_path}_{imgsz}.jpg")
    detector = YOLODetector(
        model_path=model_path,
        confidence_threshold=0.50,
        iou_threshold=0.50,
        imgsz=imgsz,
        device="cpu",
    )
    captured: dict[str, object] = {}

    class _FakeYOLO:
        names = {0: "person"}

        def predict(self, **kwargs):  # type: ignore[no-untyped-def]
            captured.update(kwargs)
            box = SimpleNamespace(
                conf=[0.6342],
                cls=[0],
                xyxy=[np.array([10.0, 20.0, 60.0, 120.0])],
            )
            return [SimpleNamespace(names=self.names, boxes=[box])]

    detector._model = _FakeYOLO()
    results = detector.detect(str(img))

    assert detector.model_name == model_path
    assert captured["imgsz"] == imgsz
    assert captured["conf"] == 0.50
    assert captured["iou"] == 0.50
    assert len(results) == 1
    assert results[0].confidence == 0.6342


def test_confidence_filtering_consistent_across_indexing_and_events(tmp_path: Path) -> None:
    """Confidence filtering >= 0.50 applies consistently to stored detections, search indexing, and events."""
    from src.indexing.search import FrameSearchQuery, SQLiteFrameSearchService

    img = _write_img(tmp_path / "frames" / "f_cons.jpg")
    repo = SQLiteRepository(tmp_path / "cons.db")
    repo.initialize()
    repo.create_session(
        MonitoringSession(
            session_id="sess-cons",
            drone_id="DRONE-01",
            name="Consistency Test",
            source_type="video_file",
            status="completed",
            started_at="2026-11-29T10:00:00Z",
            is_simulated=True,
            created_at="2026-11-29T10:00:00Z",
        )
    )
    repo.insert_frame(
        FrameRecord(
            frame_id="f-cons",
            session_id="sess-cons",
            frame_number=1,
            timestamp="2026-11-29T10:00:00Z",
            image_path=str(img),
            drone_id="DRONE-01",
            latitude=37.7749,
            longitude=-122.4194,
            altitude=35.0,
            zone="Main Gate",
            processing_status="completed",
            created_at="2026-11-29T10:00:00Z",
        )
    )
    repo.insert_detections(
        "f-cons",
        [
            ObjectDetection(
                detection_id="d-low",
                frame_id="f-cons",
                object_label="person",
                confidence=0.42,
                bbox=(10.0, 10.0, 40.0, 80.0),
                attributes={"source": "vision_ai"},
                model_name="yolov8s.pt",
                detected_at="2026-11-29T10:00:00Z",
                created_at="2026-11-29T10:00:00Z",
            ),
            ObjectDetection(
                detection_id="d-high",
                frame_id="f-cons",
                object_label="truck",
                confidence=0.73,
                bbox=(100.0, 20.0, 200.0, 110.0),
                attributes={"source": "vision_ai"},
                model_name="yolov8s.pt",
                detected_at="2026-11-29T10:00:00Z",
                created_at="2026-11-29T10:00:00Z",
            ),
        ]
    )

    # Original confidence scores remain intact in SQLite
    all_stored = repo.get_detections_by_frame("f-cons")
    assert sorted(d.confidence for d in all_stored) == [0.42, 0.73]

    # Indexing search with min_confidence=0.50 returns only >= 0.50 detections
    search_svc = SQLiteFrameSearchService(repo)
    res = search_svc.search_frames(FrameSearchQuery(session_id="sess-cons", min_confidence=0.50))
    assert res.total_count == 1
    assert [d.detection_id for d in res.results[0].detections] == ["d-high"]

    # Event generation with 0.50 threshold ignores 0.42 person and triggers only on 0.73 truck
    comp = repo.get_frame_with_detections("f-cons")
    assert comp is not None
    events = RuleEvaluationService(
        SecurityRuleConfig(
            restricted_zones=("Main Gate",),
            person_confidence_threshold=0.50,
            vehicle_confidence_threshold=0.50,
            operating_hours_start="00:00",
            operating_hours_end="00:00",
        )
    ).evaluate_session("sess-cons", [comp])
    assert len(events) == 1
    assert events[0].event_type == "VEHICLE_IN_RESTRICTED_ZONE"
    assert events[0].detection_ids == ["d-high"]
    assert events[0].confidence_scores == [0.73]


def test_security_relevant_classes_six_classes_and_general_validation(tmp_path: Path) -> None:
    """SECURITY_RELEVANT_CLASSES contains exactly the six target classes and works end-to-end."""
    assert SECURITY_RELEVANT_CLASSES == (
        "person",
        "car",
        "truck",
        "bus",
        "motorcycle",
        "bicycle",
    )

    img = _write_img(tmp_path / "six_classes.jpg")
    detector = YOLODetector(
        model_path="yolov8s.pt",
        confidence_threshold=0.50,
        iou_threshold=0.50,
        imgsz=800,
        allowed_classes=SECURITY_RELEVANT_CLASSES,
        device="cpu",
    )
    captured_kwargs: dict[str, object] = {}

    class _CocoSixYOLO:
        names = {
            0: "person",
            1: "bicycle",
            2: "car",
            3: "motorcycle",
            5: "bus",
            7: "truck",
        }

        def predict(self, **kwargs):  # type: ignore[no-untyped-def]
            captured_kwargs.update(kwargs)
            boxes = [
                SimpleNamespace(conf=[0.90], cls=[0], xyxy=[np.array([10.0, 10.0, 30.0, 60.0])]),
                SimpleNamespace(conf=[0.85], cls=[2], xyxy=[np.array([40.0, 10.0, 80.0, 50.0])]),
                SimpleNamespace(conf=[0.80], cls=[7], xyxy=[np.array([90.0, 10.0, 150.0, 60.0])]),
                SimpleNamespace(conf=[0.75], cls=[5], xyxy=[np.array([10.0, 80.0, 70.0, 130.0])]),
                SimpleNamespace(conf=[0.70], cls=[3], xyxy=[np.array([80.0, 80.0, 120.0, 120.0])]),
                SimpleNamespace(conf=[0.65], cls=[1], xyxy=[np.array([130.0, 80.0, 165.0, 120.0])]),
            ]
            return [SimpleNamespace(names=self.names, boxes=boxes)]

    detector._model = _CocoSixYOLO()
    assert detector.get_unsupported_classes() == ()
    assert detector.get_unsupported_classes(("person", "unknown_obj")) == ("unknown_obj",)

    dets = detector.detect(str(img))
    assert captured_kwargs["imgsz"] == 800
    assert captured_kwargs["classes"] == [0, 1, 2, 3, 5, 7]
    assert [d.label for d in dets] == [
        "person",
        "car",
        "truck",
        "bus",
        "motorcycle",
        "bicycle",
    ]



