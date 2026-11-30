"""Tests for dynamic facility zones, 10 standard types, location priority, and zone-based rules."""

from pathlib import Path

import pytest

from src.context.geofencing import resolve_dynamic_location
from src.context.models import STANDARD_ZONE_TYPES, FacilityZone, GPSPoint
from src.context.zone_repository import FacilityZoneRepository
from src.database.models import FrameRecord, FrameWithDetections, ObjectDetection
from src.database.repository import SQLiteRepository
from src.events.models import SecurityRuleConfig
from src.events.rules import (
    EVENT_TYPE_PERSON_RESTRICTED,
    EVENT_TYPE_VEHICLE_RESTRICTED,
    RuleEvaluationService,
)


def test_standard_ten_zone_types_custom_rename_duplicate_and_disable(tmp_path: Path) -> None:
    """All 10 standard zone types work; duplicate names rejected; rename & disable work."""
    assert len(STANDARD_ZONE_TYPES) == 10
    assert set(STANDARD_ZONE_TYPES) == {
        "Parking Area",
        "Warehouse Entrance",
        "Loading Dock",
        "North Fence",
        "South Gate",
        "Roof",
        "Restricted Area",
        "Roadside",
        "Backyard",
        "Building Entrance",
    }

    repo = SQLiteRepository(tmp_path / "zones.db")
    zrepo = FacilityZoneRepository(repo)

    z1 = zrepo.create_zone("South Gate", "South Gate", "Southern access", "High")
    z2 = zrepo.create_zone("Custom Fuel Yard", "Chemical Storage", "Custom type", "Critical")
    assert z1.enabled is True
    assert z2.zone_type == "Chemical Storage"

    # Duplicate name (case-insensitive) must be rejected
    with pytest.raises(ValueError):
        zrepo.create_zone("south gate", "South Gate", "Dup", "Low")

    # Rename & disable
    renamed = zrepo.update_zone(
        z1.zone_id, "South Gate West", "South Gate", "Renamed", "High", enabled=False
    )
    assert renamed is not None
    assert renamed.name == "South Gate West"
    assert renamed.enabled is False

    # Disabled zones must not appear in enabled_only restricted zone names
    restricted = zrepo.get_restricted_zone_names(("High", "Critical"), enabled_only=True)
    assert "South Gate West" not in restricted
    assert "Custom Fuel Yard" in restricted


def test_dynamic_location_resolution_priority_and_no_main_gate_default() -> None:
    """Location resolution follows priority and falls back to Unknown Location, never Main Gate."""
    poly = [
        GPSPoint(latitude=10.0, longitude=10.0),
        GPSPoint(latitude=10.0, longitude=10.1),
        GPSPoint(latitude=10.1, longitude=10.1),
        GPSPoint(latitude=10.1, longitude=10.0),
    ]
    zones = [
        FacilityZone(
            zone_id="z1",
            name="South Gate",
            zone_type="South Gate",
            security_level="High",
            enabled=True,
            polygon_boundary=poly,
            created_at="2026-11-30T10:00:00Z",
            updated_at="2026-11-30T10:00:00Z",
        )
    ]

    # 1. Real GPS inside polygon -> Real + South Gate
    loc, src, conf = resolve_dynamic_location(10.05, 10.05, False, zones)
    assert (loc, src) == ("South Gate", "Real")
    assert "High" in conf

    # 2. Missing telemetry + no visual context -> Unknown Location (never Main Gate)
    loc_unk, src_unk, conf_unk = resolve_dynamic_location(None, None, False, zones)
    assert loc_unk == "Unknown Location"
    assert src_unk == "Simulated"
    assert conf_unk == "Unmapped"

    # 3. Visual context fallback when telemetry unavailable
    loc_vis, _, conf_vis = resolve_dynamic_location(
        None, None, False, zones, visual_context="Truck near South Gate entrance"
    )
    assert loc_vis == "South Gate"
    assert "Visual Context" in conf_vis


def test_zone_based_rules_critical_disabled_and_unknown_location() -> None:
    """Rules work for any zone name, honor Critical/disabled zones, and ignore Unknown Location."""
    zones = [
        FacilityZone(
            zone_id="zc",
            name="Vault Roof",
            zone_type="Roof",
            security_level="Critical",
            enabled=True,
            created_at="2026-11-30T10:00:00Z",
            updated_at="2026-11-30T10:00:00Z",
        ),
        FacilityZone(
            zone_id="zd",
            name="South Gate",
            zone_type="South Gate",
            security_level="High",
            enabled=False,
            created_at="2026-11-30T10:00:00Z",
            updated_at="2026-11-30T10:00:00Z",
        ),
    ]
    cfg = SecurityRuleConfig(
        restricted_zones=(),
        operating_hours_start="00:00",
        operating_hours_end="00:00",
    )
    evaluator = RuleEvaluationService(cfg, zones=zones)

    def _mk(fid: str, zone: str, lbl: str) -> FrameWithDetections:
        return FrameWithDetections(
            frame=FrameRecord(
                frame_id=fid,
                session_id="s-z",
                frame_number=1,
                timestamp="2026-11-30T10:00:00Z",
                drone_id="D1",
                latitude=0.0,
                longitude=0.0,
                altitude=30.0,
                zone=zone,
                processing_status="completed",
                created_at="2026-11-30T10:00:00Z",
            ),
            detections=[
                ObjectDetection(
                    detection_id=f"{fid}-d1",
                    frame_id=fid,
                    object_label=lbl,
                    confidence=0.85,
                    created_at="2026-11-30T10:00:00Z",
                )
            ],
        )

    # Critical zone -> CRITICAL alert
    ev_crit = evaluator.evaluate_session("s-z", [_mk("f1", "Vault Roof", "person")])
    assert len(ev_crit) == 1
    assert ev_crit[0].event_type == EVENT_TYPE_PERSON_RESTRICTED
    assert ev_crit[0].severity == "CRITICAL"
    assert ev_crit[0].zone == "Vault Roof"

    # Disabled zone -> no zone-specific alert
    assert evaluator.evaluate_session("s-z", [_mk("f2", "South Gate", "person")]) == []

    # Unknown Location -> no restricted-zone alert
    assert evaluator.evaluate_session("s-z", [_mk("f3", "Unknown Location", "car")]) == []
