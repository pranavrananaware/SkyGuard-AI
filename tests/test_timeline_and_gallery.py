"""Regression and integration tests for Event Timeline normalization and Analyzed Frames gallery."""

from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

from src.dashboard.video_ingestion import build_gallery_items, normalize_timeline_events
from src.database.models import FrameRecord, MonitoringSession, ObjectDetection
from src.database.repository import SQLiteRepository
from src.events.models import EventFilterQuery, SecurityEventRecord
from src.events.repository import SecurityEventRepository
from src.vision.annotator import annotate_frame_image
from src.vision.detector import DetectionResult


def _make_event(event_id: str, severity: str = "HIGH") -> SecurityEventRecord:
    return SecurityEventRecord(
        event_id=event_id,
        session_id="sess-1",
        event_type="PERSON_IN_RESTRICTED_ZONE",
        severity=severity,  # type: ignore[arg-type]
        title=f"Event {event_id}",
        explanation="Person detected in Main Gate.",
        zone="Main Gate",
        start_timestamp="2026-11-30T01:00:00Z",
        end_timestamp="2026-11-30T01:00:00Z",
        frame_ids=["f1"],
        triggered_rule="Person in Restricted Zone",
        created_at="2026-11-30T01:00:00Z",
    )


def _write_img(path: Path, w: int = 320, h: int = 180) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = np.zeros((h, w, 3), dtype=np.uint8)
    assert cv2.imwrite(str(path), img)
    return path


def test_normalize_timeline_events_handles_all_shapes_and_malformed_safely() -> None:
    """Event Timeline normalization handles tuples, nested lists, None, empty, and malformed items."""
    assert normalize_timeline_events(None) == []
    assert normalize_timeline_events([]) == []
    assert normalize_timeline_events(([], 0)) == []

    ev1 = _make_event("e1", "HIGH")
    ev2 = _make_event("e2", "CRITICAL")

    # Single event object
    single = normalize_timeline_events(ev1)
    assert len(single) == 1
    assert single[0]["severity"] == "HIGH"

    # Repository (events, total) tuple
    from_tuple = normalize_timeline_events(([ev1, ev2], 2))
    assert [e["event_id"] for e in from_tuple] == ["e1", "e2"]

    # Nested lists with duplicate event_id deduplicated
    nested = normalize_timeline_events([[ev1], [ev1, ev2]])
    assert [e["event_id"] for e in nested] == ["e1", "e2"]

    # Missing optional attributes (SimpleNamespace with only required fields)
    minimal = SimpleNamespace(
        severity="MEDIUM",
        start_timestamp="2026-11-30T01:05:00Z",
        title="Minimal Event",
        explanation="Valid minimal event.",
    )
    assert len(normalize_timeline_events([minimal])) == 1

    # Malformed records (missing severity, blank title, None, int) must be skipped, not defaulted
    malformed_missing_sev = SimpleNamespace(
        event_id="bad1",
        severity=None,
        start_timestamp="2026-11-30T01:05:00Z",
        title="No Severity",
        explanation="Should be skipped.",
    )
    malformed_blank_title = {"severity": "HIGH", "timestamp": "2026-11-30T01:05:00Z", "title": "  ", "explanation": "x"}
    res = normalize_timeline_events([None, 123, malformed_missing_sev, malformed_blank_title, ev1])
    assert [e["event_id"] for e in res] == ["e1"]


def test_build_gallery_items_uses_existing_frames_and_detections_without_yolo(tmp_path: Path) -> None:
    """Gallery uses stored frames/detections, handles empty/missing frames, and preserves track IDs."""
    repo = SQLiteRepository(tmp_path / "gal.db")
    repo.initialize()
    repo.create_session(
        MonitoringSession(
            session_id="sess-gal",
            drone_id="DRONE-01",
            name="Gallery Test",
            source_type="video_file",
            status="completed",
            started_at="2026-11-30T01:00:00Z",
            is_simulated=True,
            created_at="2026-11-30T01:00:00Z",
        )
    )

    f1_orig = _write_img(tmp_path / "frames" / "f1.jpg", w=640, h=360)
    f2_orig = _write_img(tmp_path / "frames" / "f2.jpg", w=640, h=360)
    f1_ann = annotate_frame_image(
        f1_orig,
        tmp_path / "ann" / "f1.jpg",
        [
            DetectionResult("truck", 0.92, (40.0, 50.0, 240.0, 190.0), track_id=4),
            DetectionResult("car", 0.87, (300.0, 80.0, 420.0, 170.0), track_id=None),
        ],
    )
    # Verify annotated frame preserves original aspect ratio and dimensions for proportional UI scaling
    ann_img = cv2.imread(str(f1_ann))
    assert ann_img is not None
    assert ann_img.shape[:2] == (360, 640)

    for idx, (orig, ann) in enumerate(
        [(str(f1_orig), str(f1_ann)), (str(f2_orig), None), (str(tmp_path / "missing.jpg"), None)],
        start=1,
    ):
        repo.insert_frame(
            FrameRecord(
                frame_id=f"gf-{idx}",
                session_id="sess-gal",
                frame_number=idx,
                timestamp=f"2026-11-30T01:00:{idx * 2:02d}Z",
                image_path=orig,
                annotated_image_path=ann,
                drone_id="DRONE-01",
                latitude=37.7749,
                longitude=-122.4194,
                altitude=35.0,
                zone="Main Gate",
                processing_status="completed",
                created_at="2026-11-30T01:00:00Z",
            )
        )

    repo.insert_detections(
        "gf-1",
        [
            ObjectDetection(
                detection_id="d1",
                frame_id="gf-1",
                object_label="truck",
                confidence=0.92,
                bbox=(40.0, 50.0, 240.0, 190.0),
                attributes={"source": "vision_ai"},
                track_id=4,
                created_at="2026-11-30T01:00:00Z",
            ),
            ObjectDetection(
                detection_id="d2",
                frame_id="gf-1",
                object_label="car",
                confidence=0.87,
                bbox=(300.0, 80.0, 420.0, 170.0),
                attributes={"source": "vision_ai"},
                track_id=None,
                created_at="2026-11-30T01:00:00Z",
            ),
        ],
    )

    items = build_gallery_items(repo, "sess-gal", min_confidence=0.50, max_frames=12)
    assert len(items) == 3

    # Frame 1: annotated image used, per-frame count = 2, track ID preserved only where valid
    assert items[0]["display_path"] == str(f1_ann)
    assert items[0]["detection_count"] == 2
    assert items[0]["image_available"] is True
    assert [d.track_id for d in items[0]["detections"]] == [4, None]

    # Frame 2: no detections -> original frame displayed, count = 0
    assert items[1]["display_path"] == str(f2_orig)
    assert items[1]["detection_count"] == 0
    assert items[1]["image_available"] is True

    # Frame 3: missing image handled gracefully without crash
    assert items[2]["image_available"] is False
    assert items[2]["display_path"] is None


def test_existing_analyzed_session_preserved_and_renderable() -> None:
    """If data/skyguard.db has vid-ef13b408109a-2_00s-perimeter_alpha, timeline & gallery load intact."""
    db_path = Path(r"D:\SkyGuard AI\data\skyguard.db")
    if not db_path.is_file():
        return
    repo = SQLiteRepository(db_path)
    repo.initialize()
    sid = "vid-ef13b408109a-2_00s-perimeter_alpha"
    if repo.get_session(sid) is None:
        return

    raw_events = SecurityEventRepository(repo).list_events(
        EventFilterQuery(session_id=sid, limit=25)
    )
    timeline = normalize_timeline_events(raw_events)
    assert len(timeline) == 22

    gallery = build_gallery_items(repo, sid, min_confidence=0.50, max_frames=12)
    assert len(gallery) == 12
    assert all(item["image_available"] for item in gallery)
