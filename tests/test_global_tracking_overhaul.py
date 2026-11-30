"""Comprehensive global tests for central aggregation, BoT-SORT/ByteTrack tracking, and cross-page consistency."""

from pathlib import Path

import pytest

from src.agent.analyst import GroundedSecurityAnalystAgent
from src.config import get_config
from src.database.models import FrameRecord, MonitoringSession, ObjectDetection
from src.database.repository import SQLiteRepository
from src.indexing.aggregation import SessionAnalyticsService
from src.indexing.search import FrameSearchQuery, SQLiteFrameSearchService
from src.summarization.summarizer import SQLitePatrolSummarizer
from src.vision.tracker import YOLOObjectTracker
from src.vision.yolo_detector import YOLODetector


def _seed_session_with_frames(
    repo: SQLiteRepository,
    session_id: str,
    frame_count: int,
    detections_per_frame: list[list[tuple[str, float, int | None]]],
) -> None:
    repo.create_session(
        MonitoringSession(
            session_id=session_id,
            drone_id="DRONE-01",
            name=f"Session {session_id}",
            status="completed",
            started_at="2026-11-30T10:00:00Z",
            created_at="2026-11-30T10:00:00Z",
        )
    )
    for idx in range(frame_count):
        fn = idx + 1
        fid = f"{session_id}-f{fn:04d}"
        ts = f"2026-11-30T10:{idx // 60:02d}:{idx % 60:02d}Z"
        repo.insert_frame(
            FrameRecord(
                frame_id=fid,
                session_id=session_id,
                drone_id="DRONE-01",
                frame_number=fn,
                timestamp=ts,
                latitude=12.9716,
                longitude=77.5946,
                altitude=35.0,
                zone="Loading Dock",
                processing_status="completed",
                created_at="2026-11-30T10:00:00Z",
            )
        )
        det_objs = []
        for d_idx, (lbl, conf, tid) in enumerate(detections_per_frame[idx], start=1):
            det_objs.append(
                ObjectDetection(
                    detection_id=f"{fid}-d{d_idx:03d}",
                    frame_id=fid,
                    object_label=lbl,
                    confidence=conf,
                    bbox=(10.0 * d_idx, 20.0, 50.0 * d_idx, 80.0),
                    track_id=tid,
                    attributes={"uncertain": False},
                    created_at=ts,
                )
            )
        repo.replace_detections_for_frame(fid, det_objs, processing_status="completed")


def test_100_frames_same_object_counts_as_one_unique_object(tmp_path: Path) -> None:
    """1 & 2 & 7: Same truck across 100 frames counts as 1 unique tracked object and 100 frame detections."""
    db_path = tmp_path / "global.db"
    repo = SQLiteRepository(db_path)
    repo.initialize()
    _seed_session_with_frames(repo, "s100", 100, [[("truck", 0.85, 1)] for _ in range(100)])

    agg = SessionAnalyticsService(repo).aggregate_session("s100")
    assert agg is not None
    assert agg.unique_tracked_objects == 1
    assert agg.total_frame_detections == 100
    assert agg.untracked_detections == 0
    assert agg.tracks[0].frame_count == 100
    assert agg.quality.tracking_association_pct == pytest.approx(100.0)


def test_session_scoped_tracks_and_untracked_and_dynamic_classes_survive_restart(tmp_path: Path) -> None:
    """3,4,5,6,9,10,12,13,15,17,18: Multi-session, multi-class, unknown class, untracked, legacy, search, summarizer, AI."""
    db_path = tmp_path / "restart.db"
    repo1 = SQLiteRepository(db_path)
    repo1.initialize()

    # Session A: truck #1 (2 frames), custom unknown class 'forklift' #2 (2 frames), 1 untracked car
    _seed_session_with_frames(
        repo1,
        "sess-a",
        2,
        [
            [("truck", 0.80, 1), ("forklift", 0.75, 2), ("car", 0.60, None)],
            [("truck", 0.82, 1), ("forklift", 0.77, 2)],
        ],
    )
    # Session B: same track_id=1 for a different truck in a separate session
    _seed_session_with_frames(
        repo1,
        "sess-b",
        2,
        [
            [("truck", 0.70, 1)],
            [("truck", 0.72, 1)],
        ],
    )
    # Legacy session C: zero track IDs (pre-tracking compatibility)
    _seed_session_with_frames(
        repo1,
        "sess-legacy",
        1,
        [[("person", 0.65, None)]],
    )

    # Simulate application restart with fresh SQLiteRepository instance
    repo2 = SQLiteRepository(db_path)
    svc = SessionAnalyticsService(repo2)
    global_agg = svc.aggregate_sessions()

    assert global_agg.videos_analyzed == 3
    # sess-a has 2 unique (#1, #2), sess-b has 1 unique (#1), sess-legacy has 0 -> total 3
    assert global_agg.unique_tracked_objects == 3
    assert global_agg.total_frame_detections == 8
    assert global_agg.untracked_detections == 2

    by_cls = {cb.object_class: cb for cb in global_agg.class_breakdown}
    assert by_cls["truck"].unique_tracked_objects == 2
    assert by_cls["truck"].frame_detections == 4
    assert by_cls["forklift"].unique_tracked_objects == 1
    assert by_cls["forklift"].frame_detections == 2
    assert by_cls["car"].unique_tracked_objects == 0
    assert by_cls["car"].untracked_detections == 1
    assert by_cls["person"].unique_tracked_objects == 0
    assert by_cls["person"].untracked_detections == 1

    # Search preserves track_id
    search_res = SQLiteFrameSearchService(repo2).search_frames(
        FrameSearchQuery(object_label="truck", security_classes_only=False)
    )
    assert search_res.total_count == 4
    assert all(d.track_id == 1 for item in search_res.results for d in item.detections if d.object_label == "truck")

    # Summarizer & AI Security Analyst agree with SessionAnalyticsService
    summary = SQLitePatrolSummarizer(repo2, security_classes_only=False).summarize_multiple()
    assert summary.unique_tracked_objects == 3
    assert summary.confident_detections == 8
    assert summary.untracked_detections == 2

    from src.config import AppConfig
    agent = GroundedSecurityAnalystAgent(repo2, config=AppConfig(llm_provider="offline"))
    resp = agent.ask("How many unique trucks were detected?")
    assert resp.mode == "offline_fallback"
    assert "truck" in resp.answer.lower()


def test_default_pipeline_uses_botsort_and_half_second_interval(monkeypatch) -> None:
    """16 & 20: Default config enables BoT-SORT and 0.5s interval; tracker instantiates cleanly."""
    monkeypatch.delenv("ENABLE_OBJECT_TRACKING", raising=False)
    monkeypatch.delenv("TRACKER_CONFIG", raising=False)
    monkeypatch.delenv("DEFAULT_FRAME_INTERVAL_SEC", raising=False)
    from importlib import reload
    import src.config as cfg_mod

    reload(cfg_mod)
    cfg = cfg_mod.get_config()
    assert cfg.enable_object_tracking is True
    assert cfg.tracker_config == "botsort.yaml"
    assert cfg.default_frame_interval_sec == pytest.approx(0.5)

    det = YOLODetector(model_path="yolov8s.pt")
    trk = YOLOObjectTracker(det, tracker_config=cfg.tracker_config)
    inst = trk._get_or_create_tracker()
    assert inst.__class__.__name__ == "BOTSORT"
    # Tracker state persists until explicit reset
    assert trk._get_or_create_tracker() is inst
    trk.reset()
    assert trk._byte_tracker is None
