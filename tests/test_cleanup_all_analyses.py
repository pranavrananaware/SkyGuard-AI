"""Tests for complete cleanup of all video analysis sessions while preserving zones & uploads."""

from pathlib import Path

from src.context.zone_repository import FacilityZoneRepository
from src.database.models import (
    FrameDescriptionRecord,
    FrameRecord,
    MonitoringSession,
    ObjectDetection,
)
from src.database.repository import SQLiteRepository
from src.events.models import SecurityEventRecord
from src.events.repository import SecurityEventRepository


def test_delete_all_analyses_preserves_zones_and_uploads(tmp_path: Path) -> None:
    """delete_all_analyses removes all analysis data/files while preserving zones and uploads."""
    db_path = tmp_path / "cleanup.db"
    frames_dir = tmp_path / "frames"
    ann_dir = tmp_path / "annotated"
    uploads_dir = tmp_path / "uploads"
    frames_dir.mkdir(parents=True)
    ann_dir.mkdir(parents=True)
    uploads_dir.mkdir(parents=True)

    orig_video = uploads_dir / "patrol.mp4"
    orig_video.write_bytes(b"video-bytes")
    gen_frame = frames_dir / "sess-1" / "f1.jpg"
    gen_frame.parent.mkdir(parents=True)
    gen_frame.write_bytes(b"frame")
    gen_ann = ann_dir / "sess-1" / "f1.jpg"
    gen_ann.parent.mkdir(parents=True)
    gen_ann.write_bytes(b"ann")

    repo = SQLiteRepository(db_path)
    repo.initialize()
    zrepo = FacilityZoneRepository(repo)
    zrepo.seed_default_zones()
    zrepo.create_zone("Custom South Yard", "South Gate", "Custom", "High")
    zones_before = len(zrepo.list_zones())

    repo.create_session(
        MonitoringSession(
            session_id="sess-1",
            drone_id="D1",
            name="Test",
            source_type="video_file",
            status="completed",
            started_at="2026-11-30T10:00:00Z",
            is_simulated=True,
            created_at="2026-11-30T10:00:00Z",
        )
    )
    repo.insert_frame_with_detections(
        FrameRecord(
            frame_id="f1",
            session_id="sess-1",
            frame_number=1,
            timestamp="2026-11-30T10:00:00Z",
            image_path=str(gen_frame),
            annotated_image_path=str(gen_ann),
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
                frame_id="f1",
                object_label="car",
                confidence=0.85,
                track_id=3,
                created_at="2026-11-30T10:00:00Z",
            )
        ],
    )
    repo.upsert_frame_description(
        FrameDescriptionRecord(
            frame_id="f1",
            description="A car near the gate.",
            model_name="gemini-3.5-flash-lite",
            provider="gemini",
            processing_status="completed",
            processed_at="2026-11-30T10:00:05Z",
        )
    )
    SecurityEventRepository(repo).upsert_events(
        [
            SecurityEventRecord(
                event_id="e1",
                session_id="sess-1",
                event_type="VEHICLE_IN_RESTRICTED_ZONE",
                severity="MEDIUM",
                title="Vehicle",
                explanation="Vehicle in zone",
                zone="Main Gate",
                start_timestamp="2026-11-30T10:00:00Z",
                end_timestamp="2026-11-30T10:00:00Z",
                frame_ids=["f1"],
                triggered_rule="Vehicle in Restricted Zone",
                created_at="2026-11-30T10:00:00Z",
            )
        ]
    )

    res = repo.delete_all_analyses(
        extracted_frames_dir=frames_dir,
        annotated_frames_dir=ann_dir,
    )
    assert res["sessions_deleted"] == 1
    assert res["frames_deleted"] == 1
    assert res["detections_deleted"] == 1
    assert res["events_deleted"] == 1
    assert res["vlm_descriptions_deleted"] == 1
    assert res["files_deleted"] == 2
    assert res["integrity_check"] == "ok"

    assert repo.list_sessions() == []
    assert repo.count_frames_and_detections() == (0, 0)
    assert len(zrepo.list_zones()) == zones_before
    assert orig_video.is_file()
    assert not gen_frame.exists()
    assert not gen_ann.exists()
