"""Phase 4 pytest suite for YOLO detector wrapper, annotation, inference, and search."""

from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.config import AppConfig
from src.database.models import FrameRecord, MonitoringSession
from src.database.repository import SQLiteRepository
from src.indexing.search import FrameSearchQuery, SQLiteFrameSearchService
from src.vision.annotator import annotate_frame_image
from src.vision.detector import (
    COMPLETED_DETECTION_STATUS,
    FAILED_DETECTION_STATUS,
    PENDING_DETECTION_STATUS,
    DetectionResult,
)
from src.vision.inference_service import DetectionInferenceService
from src.vision.yolo_detector import ModelLoadError, YOLODetector


class _MockVisionDetector:
    """Deterministic mock detector for offline automated testing."""

    def __init__(
        self,
        detections: list[DetectionResult] | None = None,
        fail_on_substring: str | None = None,
    ) -> None:
        self._detections = detections or []
        self._fail_on = fail_on_substring
        self.calls: list[str] = []

    @property
    def model_name(self) -> str:
        return "mock-yolov8n"

    def detect(
        self, frame_path: str, confidence_threshold: float | None = None
    ) -> list[DetectionResult]:
        self.calls.append(frame_path)
        if self._fail_on and self._fail_on in frame_path:
            raise RuntimeError("Simulated inference failure")
        threshold = 0.0 if confidence_threshold is None else confidence_threshold
        return [d for d in self._detections if d.confidence >= threshold]


def _write_sample_image(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = np.zeros((240, 320, 3), dtype=np.uint8)
    img[:, :] = (40, 90, 140)
    assert cv2.imwrite(str(path), img)
    return path


def _seed_session_with_frames(
    repo: SQLiteRepository, frame_paths: list[Path], session_id: str = "sess-p4"
) -> list[FrameRecord]:
    repo.initialize()
    repo.create_session(
        MonitoringSession(
            session_id=session_id,
            drone_id="DRONE-01",
            name="Phase 4 Test Session",
            source_type="video_file",
            status="completed",
            started_at="2026-11-29T10:00:00Z",
            is_simulated=True,
            created_at="2026-11-29T10:00:00Z",
        )
    )
    records: list[FrameRecord] = []
    for idx, img_path in enumerate(frame_paths, start=1):
        rec = FrameRecord(
            frame_id=f"{session_id}-f{idx:04d}",
            session_id=session_id,
            frame_number=idx,
            timestamp=f"2026-11-29T10:0{idx}:00Z",
            image_path=str(img_path),
            drone_id="DRONE-01",
            latitude=37.7749,
            longitude=-122.4194,
            altitude=35.0,
            zone="Main Gate" if idx == 1 else "Warehouse",
            scene_description="Pending detection",
            processing_status=PENDING_DETECTION_STATUS,
            created_at="2026-11-29T10:00:00Z",
        )
        repo.insert_frame(rec)
        records.append(rec)
    return records


def test_yolo_detector_initialization_and_validation() -> None:
    """YOLODetector validates confidence thresholds and exposes model_name."""
    detector = YOLODetector(model_path="yolov8n.pt", confidence_threshold=0.35, device="cpu")
    assert detector.model_name == "yolov8n.pt"
    assert detector.device == "cpu"

    with pytest.raises(ValueError):
        YOLODetector(confidence_threshold=1.5)


def test_yolo_detector_model_load_failure(tmp_path: Path) -> None:
    """Invalid/missing local model weights must raise ModelLoadError cleanly."""
    bad_weights = tmp_path / "nonexistent_weights.pt"
    detector = YOLODetector(model_path=str(bad_weights), device="cpu")
    with pytest.raises(ModelLoadError):
        detector.load_model()


def test_yolo_detector_inference_and_confidence_filtering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """YOLODetector parses boxes, filters by confidence, and caches the loaded model."""
    img_path = _write_sample_image(tmp_path / "frame.jpg")
    detector = YOLODetector(model_path="yolov8n.pt", confidence_threshold=0.5, device="cpu")

    class _FakeTensor:
        def __init__(self, values: list[float] | float) -> None:
            self._v = values

        def item(self) -> float:
            assert isinstance(self._v, (int, float))
            return float(self._v)

        def tolist(self) -> list[float]:
            assert isinstance(self._v, list)
            return self._v

    fake_boxes = [
        SimpleNamespace(
            conf=[_FakeTensor(0.88)],
            cls=[_FakeTensor(0)],
            xyxy=[_FakeTensor([10.0, 20.0, 100.0, 200.0])],
        ),
        SimpleNamespace(
            conf=[_FakeTensor(0.30)],
            cls=[_FakeTensor(2)],
            xyxy=[_FakeTensor([50.0, 60.0, 120.0, 140.0])],
        ),
    ]
    fake_result = SimpleNamespace(names={0: "person", 2: "car"}, boxes=fake_boxes)

    predict_calls = 0

    class _FakeYOLO:
        def predict(self, **kwargs):  # type: ignore[no-untyped-def]
            nonlocal predict_calls
            predict_calls += 1
            return [fake_result]

    detector._model = _FakeYOLO()
    detections = detector.detect(str(img_path))

    assert predict_calls == 1
    assert len(detections) == 1
    assert detections[0].label == "person"
    assert detections[0].confidence == pytest.approx(0.88, abs=1e-4)
    assert detections[0].bbox_xyxy == (10.0, 20.0, 100.0, 200.0)
    assert detections[0].class_id == 0
    assert detections[0].model_name == "yolov8n.pt"


def test_annotated_image_creation_preserves_original(tmp_path: Path) -> None:
    """Annotated images are saved separately and original frame bytes remain unchanged."""
    orig = _write_sample_image(tmp_path / "orig.jpg")
    orig_bytes_before = orig.read_bytes()
    out = tmp_path / "annotated" / "orig.jpg"

    annotate_frame_image(
        orig,
        out,
        [
            DetectionResult(
                label="truck",
                confidence=0.91,
                bbox_xyxy=(20.0, 30.0, 200.0, 180.0),
                class_id=7,
                model_name="mock",
            )
        ],
    )
    assert out.is_file()
    assert orig.read_bytes() == orig_bytes_before
    assert out.read_bytes() != orig_bytes_before


def test_inference_persistence_duplicate_prevention_and_retry(tmp_path: Path) -> None:
    """Inference persists detections, prevents duplicates on re-run, and retries failed frames."""
    img1 = _write_sample_image(tmp_path / "frames" / "f1.jpg")
    img2 = _write_sample_image(tmp_path / "frames" / "f2_fail.jpg")

    repo = SQLiteRepository(tmp_path / "p4.db")
    frames = _seed_session_with_frames(repo, [img1, img2])

    mock_det = _MockVisionDetector(
        detections=[
            DetectionResult("person", 0.85, (10.0, 10.0, 80.0, 180.0), class_id=0),
            DetectionResult("truck", 0.72, (100.0, 40.0, 280.0, 200.0), class_id=7),
        ],
        fail_on_substring="f2_fail",
    )
    service = DetectionInferenceService(
        repository=repo,
        detector=mock_det,
        annotated_dir=tmp_path / "annotated",
        confidence_threshold=0.5,
    )

    summary = service.process_session("sess-p4")
    assert summary.frames_processed == 2
    assert summary.succeeded_count == 1
    assert summary.failed_count == 1
    assert summary.total_detections == 2
    assert summary.person_count == 1
    assert summary.vehicle_count == 1

    f1_db = repo.get_frame_by_id(frames[0].frame_id)
    f2_db = repo.get_frame_by_id(frames[1].frame_id)
    assert f1_db is not None and f1_db.processing_status == COMPLETED_DETECTION_STATUS
    assert f1_db.annotated_image_path and Path(f1_db.annotated_image_path).is_file()
    assert f2_db is not None and f2_db.processing_status == FAILED_DETECTION_STATUS
    assert f2_db.detection_error is not None

    # Re-running on completed frame must replace cleanly without duplicating detections
    repo.replace_detections_for_frame(
        frames[0].frame_id,
        repo.get_detections_by_frame(frames[0].frame_id),
        processing_status=COMPLETED_DETECTION_STATUS,
        annotated_image_path=f1_db.annotated_image_path,
    )
    assert len(repo.get_detections_by_frame(frames[0].frame_id)) == 2

    # Retry failed frame with a healthy detector
    healthy_det = _MockVisionDetector(
        detections=[DetectionResult("car", 0.90, (30.0, 50.0, 190.0, 170.0), class_id=2)]
    )
    retry_service = DetectionInferenceService(
        repository=repo,
        detector=healthy_det,
        annotated_dir=tmp_path / "annotated",
        confidence_threshold=0.5,
    )
    retry_summary = retry_service.process_session(
        "sess-p4", statuses=(FAILED_DETECTION_STATUS,)
    )
    assert retry_summary.frames_processed == 1
    assert retry_summary.succeeded_count == 1
    assert retry_summary.failed_count == 0
    f2_after = repo.get_frame_by_id(frames[1].frame_id)
    assert f2_after is not None and f2_after.processing_status == COMPLETED_DETECTION_STATUS
    assert f2_after.detection_error is None


def test_frame_search_min_confidence_filter(tmp_path: Path) -> None:
    """FrameSearchQuery min_confidence must filter frames by stored detection confidence."""
    img1 = _write_sample_image(tmp_path / "frames" / "f1.jpg")
    img2 = _write_sample_image(tmp_path / "frames" / "f2.jpg")
    repo = SQLiteRepository(tmp_path / "search_conf.db")
    frames = _seed_session_with_frames(repo, [img1, img2])

    det_low = _MockVisionDetector(
        detections=[DetectionResult("person", 0.40, (10.0, 10.0, 50.0, 100.0), class_id=0)]
    )
    det_high = _MockVisionDetector(
        detections=[DetectionResult("person", 0.92, (10.0, 10.0, 50.0, 100.0), class_id=0)]
    )

    DetectionInferenceService(repo, det_low, tmp_path / "ann", 0.25).process_session(
        "sess-p4", max_frames=1
    )
    # Mark frame 2 via det_high
    repo.update_frame_detection_status(frames[0].frame_id, COMPLETED_DETECTION_STATUS)
    DetectionInferenceService(repo, det_high, tmp_path / "ann", 0.25).process_session(
        "sess-p4", statuses=(PENDING_DETECTION_STATUS,)
    )

    search = SQLiteFrameSearchService(repo)
    all_persons = search.search_frames(FrameSearchQuery(object_label="person"))
    assert all_persons.total_count == 2

    high_conf_only = search.search_frames(
        FrameSearchQuery(object_label="person", min_confidence=0.80)
    )
    assert high_conf_only.total_count == 1
    assert high_conf_only.results[0].frame.frame_id == frames[1].frame_id
