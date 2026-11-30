"""Phase 5 pytest suite for deterministic security rules, event repository, and service."""

from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.database.models import (
    FrameRecord,
    FrameWithDetections,
    MonitoringSession,
    ObjectDetection,
)
from src.database.repository import SQLiteRepository
from src.events.models import EventFilterQuery, SecurityRuleConfig
from src.events.repository import SecurityEventRepository
from src.events.rules import (
    EVENT_TYPE_AFTER_HOURS,
    EVENT_TYPE_PERSON_RESTRICTED,
    EVENT_TYPE_POSSIBLE_LOITERING,
    EVENT_TYPE_VEHICLE_RESTRICTED,
    RuleEvaluationService,
    is_within_operating_hours,
)
from src.events.service import EventGenerationService


def _make_frame_with_dets(
    frame_id: str,
    timestamp: str,
    zone: str,
    dets: list[tuple[str, float]],
    session_id: str = "sess-p5",
    frame_number: int = 1,
) -> FrameWithDetections:
    frame = FrameRecord(
        frame_id=frame_id,
        session_id=session_id,
        frame_number=frame_number,
        timestamp=timestamp,
        image_path=None,
        drone_id="DRONE-01",
        latitude=37.7749,
        longitude=-122.4194,
        altitude=35.0,
        zone=zone,
        scene_description="Test frame",
        processing_status="completed",
        created_at="2026-11-29T10:00:00Z",
    )
    det_models = [
        ObjectDetection(
            detection_id=f"{frame_id}-d{i}",
            frame_id=frame_id,
            object_label=label,
            confidence=conf,
            bbox=(10.0, 20.0, 100.0, 200.0),
            created_at="2026-11-29T10:00:00Z",
        )
        for i, (label, conf) in enumerate(dets, start=1)
    ]
    return FrameWithDetections(frame=frame, detections=det_models)


def test_restricted_zone_person_and_vehicle_rules() -> None:
    """Person and vehicle in restricted zone above threshold must trigger events."""
    cfg = SecurityRuleConfig(
        restricted_zones=("Main Gate",),
        person_confidence_threshold=0.60,
        vehicle_confidence_threshold=0.55,
        operating_hours_start="00:00",
        operating_hours_end="00:00",  # 24/7 operating hours to isolate restricted-zone rules
    )
    evaluator = RuleEvaluationService(cfg)

    items = [
        _make_frame_with_dets(
            "f1",
            "2026-11-29T10:00:00Z",
            "Main Gate",
            [("person", 0.85), ("truck", 0.78)],
            frame_number=1,
        ),
        _make_frame_with_dets(
            "f2",
            "2026-11-29T10:01:00Z",
            "Parking Area",
            [("person", 0.90), ("car", 0.90)],
            frame_number=2,
        ),
    ]
    events = evaluator.evaluate_session("sess-p5", items)
    types = {e.event_type for e in events}
    assert EVENT_TYPE_PERSON_RESTRICTED in types
    assert EVENT_TYPE_VEHICLE_RESTRICTED in types
    assert all(e.zone == "Main Gate" for e in events)
    assert all("Simulated Zone: Main Gate" in e.title for e in events)
    assert all("Simulated Zone: Main Gate" in e.explanation for e in events)
    assert all("AI confidence:" in e.explanation for e in events)
    assert all("Rule triggered:" in e.explanation for e in events)
    assert all("does not verify a real-world restricted-zone intrusion" in e.explanation for e in events)


def test_confidence_threshold_filtering() -> None:
    """Detections below configured confidence thresholds must not trigger events."""
    cfg = SecurityRuleConfig(
        restricted_zones=("Main Gate",),
        person_confidence_threshold=0.80,
        vehicle_confidence_threshold=0.80,
        operating_hours_start="00:00",
        operating_hours_end="00:00",
    )
    evaluator = RuleEvaluationService(cfg)
    items = [
        _make_frame_with_dets(
            "f1",
            "2026-11-29T10:00:00Z",
            "Main Gate",
            [("person", 0.55), ("car", 0.60)],
        )
    ]
    assert evaluator.evaluate_session("sess-p5", items) == []


def test_after_hours_and_cross_midnight_schedules() -> None:
    """After-hours rule must handle standard and cross-midnight schedules + timezones."""
    # Standard daytime 06:00-20:00 UTC -> 23:30 UTC is after-hours
    dt_night = datetime(2026, 11, 29, 23, 30, tzinfo=timezone.utc)
    dt_day = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
    assert is_within_operating_hours(dt_day, "06:00", "20:00", "UTC") is True
    assert is_within_operating_hours(dt_night, "06:00", "20:00", "UTC") is False

    # Cross-midnight night shift 22:00-06:00 UTC -> 23:30 is within, 12:00 is outside
    assert is_within_operating_hours(dt_night, "22:00", "06:00", "UTC") is True
    assert is_within_operating_hours(dt_day, "22:00", "06:00", "UTC") is False

    cfg = SecurityRuleConfig(
        restricted_zones=(),
        operating_hours_start="22:00",
        operating_hours_end="06:00",
        operating_timezone="UTC",
    )
    evaluator = RuleEvaluationService(cfg)
    items = [
        _make_frame_with_dets(
            "f-day", "2026-11-29T12:00:00Z", "Parking Area", [("person", 0.88)], frame_number=1
        ),
        _make_frame_with_dets(
            "f-night", "2026-11-29T23:30:00Z", "Parking Area", [("person", 0.88)], frame_number=2
        ),
    ]
    events = evaluator.evaluate_session("sess-p5", items)
    assert len(events) == 1
    assert events[0].event_type == EVENT_TYPE_AFTER_HOURS
    assert events[0].frame_ids == ["f-day"]


def test_loitering_rule_and_no_identity_claim() -> None:
    """Repeated detections in the same zone over min duration trigger POSSIBLE_LOITERING."""
    cfg = SecurityRuleConfig(
        restricted_zones=("Warehouse",),
        operating_hours_start="00:00",
        operating_hours_end="00:00",
        loitering_min_observations=3,
        loitering_min_duration_sec=20.0,
        person_confidence_threshold=0.99,  # suppress single-frame rule for clarity
    )
    evaluator = RuleEvaluationService(cfg)
    items = [
        _make_frame_with_dets(
            "f1", "2026-11-29T10:00:00Z", "Warehouse", [("person", 0.70)], frame_number=1
        ),
        _make_frame_with_dets(
            "f2", "2026-11-29T10:00:12Z", "Warehouse", [("person", 0.72)], frame_number=2
        ),
        _make_frame_with_dets(
            "f3", "2026-11-29T10:00:25Z", "Warehouse", [("person", 0.75)], frame_number=3
        ),
    ]
    events = evaluator.evaluate_session("sess-p5", items)
    loitering = [e for e in events if e.event_type == EVENT_TYPE_POSSIBLE_LOITERING]
    assert len(loitering) == 1
    assert loitering[0].severity == "CRITICAL"
    assert loitering[0].duration_sec == 25.0
    assert "do not establish individual identity" in loitering[0].explanation


def test_empty_detections_and_missing_or_invalid_telemetry() -> None:
    """Empty detections and invalid/missing timestamps must be handled without crashing."""
    evaluator = RuleEvaluationService(SecurityRuleConfig())
    assert evaluator.evaluate_session("sess-empty", []) == []

    no_dets = [_make_frame_with_dets("f1", "2026-11-29T10:00:00Z", "Main Gate", [])]
    assert evaluator.evaluate_session("sess-p5", no_dets) == []

    # Invalid timestamp constructed via model_construct to simulate corrupt DB row
    bad_frame = FrameRecord.model_construct(
        frame_id="f-bad",
        session_id="sess-p5",
        frame_number=1,
        timestamp="invalid-ts",
        image_path=None,
        drone_id="DRONE-01",
        latitude=0.0,
        longitude=0.0,
        altitude=10.0,
        zone="Parking Area",
        scene_description="",
        processing_status="completed",
        created_at="2026-11-29T10:00:00Z",
    )
    bad_det = ObjectDetection(
        detection_id="d1",
        frame_id="f-bad",
        object_label="person",
        confidence=0.90,
        created_at="2026-11-29T10:00:00Z",
    )
    # Should not raise on invalid timestamp
    assert (
        evaluator.evaluate_session(
            "sess-p5", [FrameWithDetections(frame=bad_frame, detections=[bad_det])]
        )
        == []
    )


def test_event_persistence_deduplication_filtering_and_status_updates(
    tmp_path: Path,
) -> None:
    """EventGenerationService persists events, prevents duplicates, filters, and updates status."""
    db_repo = SQLiteRepository(tmp_path / "events_test.db")
    db_repo.initialize()
    db_repo.create_session(
        MonitoringSession(
            session_id="sess-db-1",
            drone_id="DRONE-01",
            name="DB Event Test",
            source_type="simulated",
            status="completed",
            started_at="2026-11-29T23:00:00Z",
            is_simulated=True,
            created_at="2026-11-29T23:00:00Z",
        )
    )
    item = _make_frame_with_dets(
        "f-db-1",
        "2026-11-29T23:15:00Z",
        "Main Gate",
        [("person", 0.91)],
        session_id="sess-db-1",
    )
    db_repo.insert_frame_with_detections(item.frame, item.detections)

    service = EventGenerationService(db_repo, SecurityRuleConfig())
    first = service.evaluate_session("sess-db-1")
    assert first.events_inserted >= 2  # PERSON_IN_RESTRICTED_ZONE + AFTER_HOURS_PRESENCE
    assert first.duplicates_skipped == 0

    event_repo = SecurityEventRepository(db_repo)
    events, total = event_repo.list_events(EventFilterQuery(zone="Main Gate"))
    assert total == first.events_inserted

    target_id = events[0].event_id
    updated = event_repo.update_event_status(target_id, "CONFIRMED")
    assert updated is not None and updated.status == "CONFIRMED"

    # Re-evaluating must skip duplicates and preserve operator-confirmed status
    second = service.evaluate_session("sess-db-1")
    assert second.events_inserted == 0
    assert second.duplicates_skipped == first.events_inserted
    persisted = event_repo.get_event_by_id(target_id)
    assert persisted is not None and persisted.status == "CONFIRMED"

    # Filter by status and date
    confirmed_events, conf_total = event_repo.list_events(
        EventFilterQuery(status="CONFIRMED", date="2026-11-29")
    )
    assert conf_total == 1
    assert confirmed_events[0].event_id == target_id
