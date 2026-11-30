"""Tests for industrial facility zone configuration, geofencing prep, and zone_source."""

from pathlib import Path
import sqlite3

from src.context.geofencing import PointInPolygonGeofenceResolver, point_in_polygon
from src.context.models import FacilityZone, GPSPoint
from src.context.zone_repository import FacilityZoneRepository
from src.database.models import FrameRecord, MonitoringSession, ObjectDetection
from src.database.repository import SQLiteRepository
from src.events.models import SecurityRuleConfig
from src.events.service import EventGenerationService
from src.telemetry.models import TelemetryRecord


def test_facility_zone_seed_create_edit_delete(tmp_path: Path) -> None:
    """FacilityZoneRepository must seed defaults and support create, edit, and delete."""
    db_repo = SQLiteRepository(tmp_path / "zones.db")
    zone_repo = FacilityZoneRepository(db_repo)

    seeded = zone_repo.seed_default_zones()
    assert seeded == 6
    # Idempotent seeding
    assert zone_repo.seed_default_zones() == 0

    restricted = zone_repo.get_restricted_zone_names(("High", "Critical"))
    assert "Main Gate" in restricted
    assert "Warehouse" in restricted
    assert "Restricted Area" in restricted
    assert "Parking Area" not in restricted

    created = zone_repo.create_zone(
        name="Fuel Depot",
        zone_type="Restricted Area",
        description="Aviation fuel storage",
        security_level="Critical",
    )
    assert zone_repo.get_zone_by_name("Fuel Depot") is not None
    assert "Fuel Depot" in zone_repo.get_restricted_zone_names(("High", "Critical"))

    updated = zone_repo.update_zone(
        zone_id=created.zone_id,
        name="Fuel Depot East",
        zone_type="Restricted Area",
        description="Updated description",
        security_level="Medium",
    )
    assert updated is not None
    assert updated.name == "Fuel Depot East"
    assert updated.security_level == "Medium"
    assert "Fuel Depot East" not in zone_repo.get_restricted_zone_names(("High", "Critical"))

    assert zone_repo.delete_zone(created.zone_id) is True
    assert zone_repo.get_zone_by_id(created.zone_id) is None


def test_simulated_vs_real_telemetry_zone_source(tmp_path: Path) -> None:
    """EventGenerationService must label zone_source='Simulated' vs 'Real' accurately."""
    db_repo = SQLiteRepository(tmp_path / "zone_source.db")
    db_repo.initialize()

    # Simulated session
    db_repo.create_session(
        MonitoringSession(
            session_id="sess-sim",
            drone_id="DRONE-SIM",
            name="Sim Session",
            source_type="video_file",
            status="completed",
            started_at="2026-11-29T10:00:00Z",
            is_simulated=True,
            created_at="2026-11-29T10:00:00Z",
        )
    )
    db_repo.insert_frame_with_detections(
        FrameRecord(
            frame_id="f-sim",
            session_id="sess-sim",
            frame_number=1,
            timestamp="2026-11-29T10:00:00Z",
            drone_id="DRONE-SIM",
            latitude=37.7749,
            longitude=-122.4194,
            altitude=30.0,
            zone="Main Gate",
            processing_status="completed",
            created_at="2026-11-29T10:00:00Z",
        ),
        [
            ObjectDetection(
                detection_id="d-sim",
                frame_id="f-sim",
                object_label="person",
                confidence=0.90,
                created_at="2026-11-29T10:00:00Z",
            )
        ],
    )

    # Real telemetry session
    db_repo.create_session(
        MonitoringSession(
            session_id="sess-real",
            drone_id="DRONE-LIVE",
            name="Real GPS Session",
            source_type="live",
            status="completed",
            started_at="2026-11-29T10:00:00Z",
            is_simulated=False,
            created_at="2026-11-29T10:00:00Z",
        )
    )
    db_repo.insert_frame_and_telemetry(
        FrameRecord(
            frame_id="f-real",
            session_id="sess-real",
            frame_number=1,
            timestamp="2026-11-29T10:00:00Z",
            drone_id="DRONE-LIVE",
            latitude=37.7749,
            longitude=-122.4194,
            altitude=30.0,
            zone="Main Gate",
            processing_status="completed",
            created_at="2026-11-29T10:00:00Z",
        ),
        TelemetryRecord(
            telemetry_id="t-real",
            session_id="sess-real",
            frame_id="f-real",
            timestamp="2026-11-29T10:00:00Z",
            drone_id="DRONE-LIVE",
            latitude=37.7749,
            longitude=-122.4194,
            altitude=30.0,
            speed_mps=5.0,
            heading_deg=90.0,
            battery_pct=88.0,
            zone="Main Gate",
            is_simulated=False,
            created_at="2026-11-29T10:00:00Z",
        ),
    )
    db_repo.insert_detections(
        "f-real",
        [
            ObjectDetection(
                detection_id="d-real",
                frame_id="f-real",
                object_label="person",
                confidence=0.90,
                created_at="2026-11-29T10:00:00Z",
            )
        ],
    )

    svc = EventGenerationService(
        db_repo,
        SecurityRuleConfig(
            restricted_zones=("Main Gate",),
            operating_hours_start="00:00",
            operating_hours_end="00:00",
        ),
    )
    sim_res = svc.evaluate_session("sess-sim")
    real_res = svc.evaluate_session("sess-real")

    assert sim_res.events[0].zone_source == "Simulated"
    assert real_res.events[0].zone_source == "Real"


def test_geofencing_preparation_point_in_polygon() -> None:
    """PointInPolygonGeofenceResolver never claims Real when telemetry is simulated."""
    square = [
        GPSPoint(latitude=37.7740, longitude=-122.4200),
        GPSPoint(latitude=37.7740, longitude=-122.4190),
        GPSPoint(latitude=37.7750, longitude=-122.4190),
        GPSPoint(latitude=37.7750, longitude=-122.4200),
    ]
    assert point_in_polygon(37.7745, -122.4195, square) is True
    assert point_in_polygon(37.7760, -122.4195, square) is False

    zone = FacilityZone(
        zone_id="z1",
        name="Main Gate",
        zone_type="Access Gate",
        description="Gate",
        security_level="High",
        polygon_boundary=square,
        created_at="2026-11-29T10:00:00Z",
        updated_at="2026-11-29T10:00:00Z",
    )
    resolver = PointInPolygonGeofenceResolver()

    # Simulated telemetry -> never geofence-verified
    sim_out = resolver.resolve_zone(37.7745, -122.4195, True, "Main Gate", [zone])
    assert sim_out.zone_source == "Simulated"
    assert sim_out.geofence_verified is False

    # Real GPS inside polygon -> geofence-verified
    real_out = resolver.resolve_zone(37.7745, -122.4195, False, "Unknown", [zone])
    assert real_out.zone_source == "Real"
    assert real_out.geofence_verified is True
    assert real_out.zone_name == "Main Gate"


def test_backward_compatible_migration_for_zone_source(tmp_path: Path) -> None:
    """Existing DB without zone_source column should migrate cleanly on initialize()."""
    db_file = tmp_path / "legacy.db"
    with sqlite3.connect(db_file) as conn:
        conn.execute(
            """
            CREATE TABLE security_events (
                event_id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                frame_id TEXT,
                event_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                zone TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                summary TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'NEW',
                created_at TEXT NOT NULL
            );
            """
        )

    repo = SQLiteRepository(db_file)
    repo.initialize()
    with repo.connect() as conn:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(security_events);").fetchall()}
        tables = {
            r["name"]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()
        }
    assert "zone_source" in cols
    assert "facility_zones" in tables
