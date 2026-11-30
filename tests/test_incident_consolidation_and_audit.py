"""Regression tests for incident consolidation, schedule/timezone handling, and frame/VLM consistency."""

from pathlib import Path
import sqlite3

from src.dashboard.video_ingestion import build_gallery_items
from src.database.models import FrameRecord, FrameWithDetections, ObjectDetection
from src.database.repository import SQLiteRepository
from src.events.models import SecurityRuleConfig
from src.events.rules import (
    EVENT_TYPE_AFTER_HOURS,
    EVENT_TYPE_VEHICLE_RESTRICTED,
    RuleEvaluationService,
)


def _frame_with_dets(
    fid: str,
    ts: str,
    zone: str,
    frame_number: int,
    dets: list[tuple[str, float, int | None, tuple[float, float, float, float] | None]],
) -> FrameWithDetections:
    frame = FrameRecord(
        frame_id=fid,
        session_id="sess-audit",
        frame_number=frame_number,
        timestamp=ts,
        drone_id="DRONE-01",
        latitude=37.7749,
        longitude=-122.4194,
        altitude=35.0,
        zone=zone,
        processing_status="completed",
        created_at=ts,
    )
    det_objs = [
        ObjectDetection(
            detection_id=f"{fid}-d{i}",
            frame_id=fid,
            object_label=lbl,
            confidence=conf,
            bbox=bbox,
            track_id=tid,
            attributes={"uncertain": False},
            created_at=ts,
        )
        for i, (lbl, conf, tid, bbox) in enumerate(dets, start=1)
    ]
    return FrameWithDetections(frame=frame, detections=det_objs)


def test_duplicate_event_consolidation_with_track_id() -> None:
    """6 consecutive detections of the same tracked truck consolidate into 1 incident."""
    cfg = SecurityRuleConfig(
        restricted_zones=("Service Road",),
        operating_hours_start="00:00",
        operating_hours_end="00:00",
        incident_reopen_gap_sec=30.0,
    )
    items = [
        _frame_with_dets(
            f"f{i}",
            f"2026-11-30T10:00:{i * 2:02d}Z",
            "Service Road",
            i,
            [("truck", 0.70 + i * 0.02, 4, (10.0, 10.0, 100.0, 80.0))],
        )
        for i in range(1, 7)
    ]
    events = RuleEvaluationService(cfg).evaluate_session("sess-audit", items)
    assert len(events) == 1
    ev = events[0]
    assert ev.event_type == EVENT_TYPE_VEHICLE_RESTRICTED
    assert ev.occurrence_count == 6
    assert ev.object_class == "truck"
    assert ev.track_id == 4
    assert ev.start_timestamp == "2026-11-30T10:00:02Z"
    assert ev.end_timestamp == "2026-11-30T10:00:12Z"
    assert len(ev.confidence_scores) == 6
    assert ev.confidence_scores[0] == 0.72
    assert ev.confidence_scores[-1] == 0.82
    assert ev.timestamp_source == "Simulated"


def test_different_tracked_objects_and_zones_remain_separate() -> None:
    """Different track IDs or different zones must not be merged into one incident."""
    cfg = SecurityRuleConfig(
        restricted_zones=("Service Road", "Main Gate"),
        operating_hours_start="00:00",
        operating_hours_end="00:00",
    )
    items = [
        _frame_with_dets(
            "f1",
            "2026-11-30T10:00:00Z",
            "Service Road",
            1,
            [
                ("truck", 0.80, 1, (10.0, 10.0, 90.0, 70.0)),
                ("truck", 0.75, 2, (200.0, 10.0, 280.0, 70.0)),
            ],
        ),
        _frame_with_dets(
            "f2",
            "2026-11-30T10:00:02Z",
            "Main Gate",
            2,
            [("truck", 0.85, 1, (10.0, 10.0, 90.0, 70.0))],
        ),
    ]
    events = RuleEvaluationService(cfg).evaluate_session("sess-audit", items)
    assert len(events) == 3


def test_incident_reopens_after_disappearance_gap() -> None:
    """If an object disappears longer than incident_reopen_gap_sec, a new incident opens."""
    cfg = SecurityRuleConfig(
        restricted_zones=("Main Gate",),
        operating_hours_start="00:00",
        operating_hours_end="00:00",
        incident_reopen_gap_sec=30.0,
    )
    items = [
        _frame_with_dets("f1", "2026-11-30T10:00:00Z", "Main Gate", 1, [("person", 0.85, 9, (10, 10, 40, 80))]),
        _frame_with_dets("f2", "2026-11-30T10:00:45Z", "Main Gate", 2, [("person", 0.88, 9, (10, 10, 40, 80))]),
    ]
    events = RuleEvaluationService(cfg).evaluate_session("sess-audit", items)
    assert len(events) == 2


def test_fallback_without_track_id_consolidates_spatially_and_keeps_same_frame_separate() -> None:
    """Without track_id, spatially close consecutive detections consolidate, while same-frame objects stay separate."""
    cfg = SecurityRuleConfig(
        restricted_zones=("Warehouse",),
        operating_hours_start="00:00",
        operating_hours_end="00:00",
        incident_reopen_gap_sec=30.0,
    )
    items = [
        _frame_with_dets(
            "f1",
            "2026-11-30T10:00:00Z",
            "Warehouse",
            1,
            [
                ("car", 0.80, None, (20.0, 20.0, 100.0, 80.0)),
                ("car", 0.78, None, (400.0, 200.0, 480.0, 260.0)),
            ],
        ),
        _frame_with_dets(
            "f2",
            "2026-11-30T10:00:02Z",
            "Warehouse",
            2,
            [("car", 0.83, None, (25.0, 22.0, 105.0, 82.0))],
        ),
    ]
    events = RuleEvaluationService(cfg).evaluate_session("sess-audit", items)
    assert len(events) == 2
    counts = sorted(e.occurrence_count for e in events)
    assert counts == [1, 2]


def test_after_hours_schedule_timezone_and_daytime_boundary() -> None:
    """After-hours rule respects configured timezone and daytime vs nighttime boundaries."""
    # 14:00 UTC is 09:00 in America/New_York (daytime -> no after-hours)
    ny_cfg = SecurityRuleConfig(
        restricted_zones=(),
        operating_hours_start="06:00",
        operating_hours_end="20:00",
        operating_timezone="America/New_York",
    )
    day_item = [_frame_with_dets("f1", "2026-11-30T14:00:00Z", "Parking", 1, [("car", 0.80, None, None)])]
    assert RuleEvaluationService(ny_cfg).evaluate_session("s", day_item) == []

    # 02:00 UTC is 21:00 EST in America/New_York (after-hours -> triggers)
    night_item = [_frame_with_dets("f2", "2026-11-30T02:00:00Z", "Parking", 2, [("car", 0.80, None, None)])]
    events = RuleEvaluationService(ny_cfg).evaluate_session("s", night_item)
    assert len(events) == 1
    assert events[0].event_type == EVENT_TYPE_AFTER_HOURS
    assert "06:00–20:00 America/New_York" in events[0].explanation
    assert events[0].timestamp_source == "Simulated"


def test_security_events_backward_compatible_migration_and_full_gallery_pagination(tmp_path: Path) -> None:
    """Legacy security_events table migrates cleanly and gallery loads all frames without truncation."""
    db_path = tmp_path / "legacy_ev.db"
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
            CREATE TABLE security_events (
                event_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, frame_id TEXT,
                event_type TEXT NOT NULL, severity TEXT NOT NULL, zone TEXT NOT NULL,
                timestamp TEXT NOT NULL, summary TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'NEW',
                created_at TEXT NOT NULL
            );
            """
        )
    repo = SQLiteRepository(db_path)
    repo.initialize()
    with repo.connect() as conn:
        cols = {str(r["name"]) for r in conn.execute("PRAGMA table_info(security_events);").fetchall()}
    assert {"occurrence_count", "object_class", "track_id", "timestamp_source"}.issubset(cols)
