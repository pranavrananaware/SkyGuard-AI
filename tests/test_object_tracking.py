"""Tests for Ultralytics ByteTrack object tracking, DB migration, and analytics."""

from pathlib import Path
import sqlite3
from types import SimpleNamespace

import cv2
import numpy as np

from src.database.models import FrameRecord, MonitoringSession, ObjectDetection
from src.database.repository import SQLiteRepository
from src.vision.annotator import annotate_frame_image
from src.vision.detector import SECURITY_RELEVANT_CLASSES, DetectionResult
from src.vision.inference_service import DetectionInferenceService
from src.vision.tracker import YOLOObjectTracker, compute_session_tracking_analytics
from src.vision.yolo_detector import YOLODetector


def _write_img(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = np.zeros((160, 240, 3), dtype=np.uint8)
    assert cv2.imwrite(str(path), img)
    return path


def _seed_session_with_frames(
    repo: SQLiteRepository, tmp_path: Path, session_id: str, frame_count: int = 3
) -> list[str]:
    repo.create_session(
        MonitoringSession(
            session_id=session_id,
            drone_id="DRONE-01",
            name=f"Session {session_id}",
            source_type="video_file",
            status="completed",
            started_at="2026-11-30T01:00:00Z",
            is_simulated=True,
            created_at="2026-11-30T01:00:00Z",
        )
    )
    frame_ids: list[str] = []
    for idx in range(1, frame_count + 1):
        fid = f"{session_id}-f{idx:03d}"
        img = _write_img(tmp_path / session_id / f"f{idx:03d}.jpg")
        repo.insert_frame(
            FrameRecord(
                frame_id=fid,
                session_id=session_id,
                frame_number=idx,
                timestamp=f"2026-11-30T01:00:{idx * 2:02d}Z",
                image_path=str(img),
                drone_id="DRONE-01",
                latitude=37.7749,
                longitude=-122.4194,
                altitude=35.0,
                zone="Main Gate",
                processing_status="pending_detection",
                created_at="2026-11-30T01:00:00Z",
            )
        )
        frame_ids.append(fid)
    return frame_ids


def test_track_id_persistence_and_empty_frames_and_session_reset(tmp_path: Path) -> None:
    """ByteTrack persists IDs across frames, handles empty frames, and resets between sessions."""
    repo = SQLiteRepository(tmp_path / "track.db")
    repo.initialize()
    _seed_session_with_frames(repo, tmp_path, "sess-a", frame_count=3)
    _seed_session_with_frames(repo, tmp_path, "sess-b", frame_count=2)

    detector = YOLODetector(
        model_path="yolov8s.pt",
        confidence_threshold=0.50,
        iou_threshold=0.50,
        imgsz=800,
        allowed_classes=SECURITY_RELEVANT_CLASSES,
        device="cpu",
    )

    reset_calls: list[int] = []
    track_calls: list[dict[str, object]] = []

    class _FakeTrackerObj:
        def reset(self) -> None:
            reset_calls.append(1)

    class _FakeTrackYOLO:
        names = {0: "person", 2: "car"}

        def __init__(self) -> None:
            self.predictor = SimpleNamespace(trackers=[_FakeTrackerObj()])

        def track(self, **kwargs):  # type: ignore[no-untyped-def]
            track_calls.append(kwargs)
            if self.predictor is None:
                self.predictor = SimpleNamespace(trackers=[_FakeTrackerObj()])
            src = str(kwargs["source"])
            if "f002" in src and "sess-a" in src:
                # Frame without detections
                return [SimpleNamespace(names=self.names, boxes=[])]
            if "sess-a" in src:
                boxes = [
                    SimpleNamespace(
                        conf=[0.82],
                        cls=[2],
                        xyxy=[np.array([10.0, 20.0, 90.0, 80.0])],
                        id=[7],
                    ),
                    # Detection without tracker ID must stay track_id=None (no fake ID)
                    SimpleNamespace(
                        conf=[0.61],
                        cls=[0],
                        xyxy=[np.array([120.0, 20.0, 150.0, 90.0])],
                        id=None,
                    ),
                ]
                return [SimpleNamespace(names=self.names, boxes=boxes)]
            # sess-b also produces track ID 7 independently
            boxes = [
                SimpleNamespace(
                    conf=[0.78],
                    cls=[2],
                    xyxy=[np.array([30.0, 30.0, 110.0, 90.0])],
                    id=[7],
                )
            ]
            return [SimpleNamespace(names=self.names, boxes=boxes)]

    detector._model = _FakeTrackYOLO()
    tracker = YOLOObjectTracker(detector, tracker_config="bytetrack.yaml")
    svc = DetectionInferenceService(
        repository=repo,
        detector=detector,
        annotated_dir=tmp_path / "ann",
        confidence_threshold=0.50,
        allowed_classes=SECURITY_RELEVANT_CLASSES,
        iou_threshold=0.50,
        enable_tracking=True,
        tracker=tracker,
    )

    sum_a = svc.process_session("sess-a")
    assert sum_a.tracking_enabled is True
    assert sum_a.frames_processed == 3
    assert sum_a.unique_tracked_objects == 1  # track_id=7 across frames 1 and 3
    assert all(c["persist"] is True and c["tracker"] == "bytetrack.yaml" for c in track_calls)

    # Frame 1 has track_id=7 and track_id=None; Frame 2 has 0 detections; Frame 3 has track_id=7
    assert repo.get_detections_by_frame("sess-a-f001")[0].track_id == 7
    assert repo.get_detections_by_frame("sess-a-f001")[1].track_id is None
    assert repo.get_detections_by_frame("sess-a-f002") == []
    assert repo.get_detections_by_frame("sess-a-f003")[0].track_id == 7

    # Process session B: tracker must reset and isolate session B's track #7 from session A
    sum_b = svc.process_session("sess-b")
    assert len(reset_calls) >= 2
    assert sum_b.unique_tracked_objects == 1

    sess_a_tracked = repo.get_tracked_detections_by_session("sess-a")
    sess_b_tracked = repo.get_tracked_detections_by_session("sess-b")
    assert [f.frame_id for f, _ in sess_a_tracked] == ["sess-a-f001", "sess-a-f003"]
    assert [f.frame_id for f, _ in sess_b_tracked] == ["sess-b-f001", "sess-b-f002"]

    analytics_a = compute_session_tracking_analytics("sess-a", sess_a_tracked)
    assert analytics_a.unique_track_count == 1
    assert analytics_a.tracks[0].track_id == 7
    assert analytics_a.tracks[0].frame_count == 2
    assert analytics_a.tracks[0].first_seen == "2026-11-30T01:00:02Z"
    assert analytics_a.tracks[0].last_seen == "2026-11-30T01:00:06Z"
    assert analytics_a.tracks[0].frame_numbers == (1, 3)


def test_tracking_disabled_preserves_detection_behavior(tmp_path: Path) -> None:
    """When enable_tracking=False, standard detect() runs and track_id remains None."""
    repo = SQLiteRepository(tmp_path / "notrack.db")
    repo.initialize()
    _seed_session_with_frames(repo, tmp_path, "sess-nt", frame_count=1)

    detector = YOLODetector(model_path="yolov8s.pt", device="cpu")

    class _DetectOnlyYOLO:
        names = {2: "car"}

        def predict(self, **kwargs):  # type: ignore[no-untyped-def]
            box = SimpleNamespace(
                conf=[0.84], cls=[2], xyxy=[np.array([15.0, 15.0, 80.0, 75.0])]
            )
            return [SimpleNamespace(names=self.names, boxes=[box])]

        def track(self, **kwargs):  # type: ignore[no-untyped-def]
            raise AssertionError("track() must not be called when tracking is disabled.")

    detector._model = _DetectOnlyYOLO()
    svc = DetectionInferenceService(
        repository=repo,
        detector=detector,
        annotated_dir=tmp_path / "ann",
        confidence_threshold=0.50,
        enable_tracking=False,
    )
    summary = svc.process_session("sess-nt")
    assert summary.tracking_enabled is False
    assert summary.unique_tracked_objects == 0
    dets = repo.get_detections_by_frame("sess-nt-f001")
    assert len(dets) == 1
    assert dets[0].track_id is None


def test_database_backward_compatible_track_id_migration(tmp_path: Path) -> None:
    """Existing SQLite DBs without detections.track_id migrate cleanly and preserve old rows."""
    db_path = tmp_path / "legacy.db"
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE monitoring_sessions (
                session_id TEXT PRIMARY KEY, drone_id TEXT NOT NULL, name TEXT NOT NULL,
                source_type TEXT NOT NULL, status TEXT NOT NULL, started_at TEXT NOT NULL,
                ended_at TEXT, is_simulated INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
            );
            CREATE TABLE frames (
                frame_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, frame_number INTEGER NOT NULL,
                timestamp TEXT NOT NULL, image_path TEXT, drone_id TEXT NOT NULL,
                latitude REAL NOT NULL, longitude REAL NOT NULL, altitude REAL NOT NULL,
                zone TEXT NOT NULL, scene_description TEXT NOT NULL DEFAULT '',
                processing_status TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE detections (
                detection_id TEXT PRIMARY KEY, frame_id TEXT NOT NULL, object_label TEXT NOT NULL,
                confidence REAL NOT NULL, bbox_json TEXT, attributes_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );
            INSERT INTO monitoring_sessions VALUES
                ('s1', 'D1', 'Legacy', 'video', 'completed', '2026-11-29T10:00:00Z', NULL, 1, '2026-11-29T10:00:00Z');
            INSERT INTO frames VALUES
                ('f1', 's1', 1, '2026-11-29T10:00:00Z', NULL, 'D1', 0.0, 0.0, 10.0, 'Main Gate', '', 'completed', '2026-11-29T10:00:00Z');
            INSERT INTO detections VALUES
                ('d1', 'f1', 'car', 0.77, '[10, 10, 50, 50]', '{}', '2026-11-29T10:00:00Z');
            """
        )

    repo = SQLiteRepository(db_path)
    repo.initialize()
    legacy_dets = repo.get_detections_by_frame("f1")
    assert len(legacy_dets) == 1
    assert legacy_dets[0].object_label == "car"
    assert legacy_dets[0].track_id is None


def test_annotator_renders_track_id_without_error(tmp_path: Path) -> None:
    """Annotator writes valid images both with and without track_id."""
    src = _write_img(tmp_path / "src.jpg")
    out_tracked = tmp_path / "out_tracked.jpg"
    out_plain = tmp_path / "out_plain.jpg"
    annotate_frame_image(
        src,
        out_tracked,
        [DetectionResult("car", 0.85, (20.0, 30.0, 120.0, 100.0), track_id=4)],
    )
    annotate_frame_image(
        src,
        out_plain,
        [DetectionResult("car", 0.85, (20.0, 30.0, 120.0, 100.0), track_id=None)],
    )
    assert out_tracked.is_file()
    assert out_plain.is_file()


def test_tracking_retains_unassociated_detections_without_dropping(tmp_path: Path) -> None:
    """Regression: tracking must retain all valid YOLO detections even when ByteTrack drops/unactivates them."""
    img1 = _write_img(tmp_path / "f1.jpg")
    img2 = _write_img(tmp_path / "f2.jpg")
    detector = YOLODetector(
        model_path="yolov8s.pt",
        confidence_threshold=0.50,
        iou_threshold=0.50,
        imgsz=800,
        allowed_classes=SECURITY_RELEVANT_CLASSES,
        device="cpu",
    )

    class _FakeBoxes:
        def __init__(self, items):  # type: ignore[no-untyped-def]
            self._items = items
            self.xywh = np.zeros((len(items), 4), dtype=np.float32)

        def __len__(self) -> int:
            return len(self._items)

        def __iter__(self):
            return iter(self._items)

        def cpu(self):  # type: ignore[no-untyped-def]
            return self

        def numpy(self):  # type: ignore[no-untyped-def]
            return self

    class _PredictYOLO:
        names = {2: "car"}

        def predict(self, **kwargs):  # type: ignore[no-untyped-def]
            b1 = SimpleNamespace(conf=[0.80], cls=[2], xyxy=[np.array([10.0, 10.0, 60.0, 50.0])])
            b2 = SimpleNamespace(conf=[0.72], cls=[2], xyxy=[np.array([100.0, 20.0, 160.0, 70.0])])
            return [
                SimpleNamespace(
                    names=self.names,
                    boxes=_FakeBoxes([b1, b2]),
                    orig_img=np.zeros((160, 240, 3), dtype=np.uint8),
                )
            ]

    detector._model = _PredictYOLO()
    tracker = YOLOObjectTracker(detector, tracker_config="bytetrack.yaml")

    # Simulate ByteTrack associating only box 0 (track_id=12) and dropping box 1
    class _PartialByteTracker:
        frame_id = 0

        def update(self, boxes_np, orig_img):  # type: ignore[no-untyped-def]
            return np.array([[10.0, 10.0, 60.0, 50.0, 12.0, 0.80, 2.0, 0.0]])

        def reset(self) -> None:
            self.frame_id = 0

    tracker._byte_tracker = _PartialByteTracker()
    tracker._active_session_id = "sess-reg"

    off_1 = detector.detect(str(img1))
    on_1 = tracker.track_frame(str(img1), session_id="sess-reg")
    assert len(on_1) == len(off_1) == 2
    assert on_1[0].track_id == 12
    assert on_1[1].track_id is None  # retained as valid detection without fake ID

    # Even if ByteTrack returns 0 tracks on frame 2, both detections are retained
    class _EmptyByteTracker:
        frame_id = 1

        def update(self, boxes_np, orig_img):  # type: ignore[no-untyped-def]
            return np.empty((0, 8), dtype=np.float32)

        def reset(self) -> None:
            self.frame_id = 0

    tracker._byte_tracker = _EmptyByteTracker()
    off_2 = detector.detect(str(img2))
    on_2 = tracker.track_frame(str(img2), session_id="sess-reg")
    assert len(on_2) == len(off_2) == 2
    assert [d.track_id for d in on_2] == [None, None]

