"""Deterministic simulated sample dataset for Phase 2 testing and Frame Explorer."""

from dataclasses import dataclass

from src.database.models import FrameRecord, MonitoringSession, ObjectDetection
from src.database.repository import SQLiteRepository

DEMO_SESSION_DAY_ID = "sim-patrol-day-001"
DEMO_SESSION_NIGHT_ID = "sim-patrol-night-002"
DEMO_SESSION_IDS: tuple[str, ...] = (DEMO_SESSION_DAY_ID, DEMO_SESSION_NIGHT_ID)


@dataclass(frozen=True)
class DemoLoadResult:
    """Outcome summary of loading simulated demo data."""

    already_loaded: bool
    sessions_inserted: int
    frames_inserted: int
    detections_inserted: int


@dataclass(frozen=True)
class DemoResetResult:
    """Outcome summary of resetting simulated demo data."""

    sessions_deleted: int
    reloaded: bool
    load_result: DemoLoadResult | None = None


def build_demo_dataset() -> tuple[
    list[MonitoringSession],
    list[tuple[FrameRecord, list[ObjectDetection]]],
]:
    """Construct the deterministic simulated dataset (clearly labeled as simulated)."""
    sessions = [
        MonitoringSession(
            session_id=DEMO_SESSION_DAY_ID,
            drone_id="DRONE-SIM-01",
            name="[SIMULATED] Daytime Perimeter Patrol — Alpha",
            source_type="simulated",
            status="completed",
            started_at="2026-11-28T09:00:00Z",
            ended_at="2026-11-28T09:30:00Z",
            is_simulated=True,
            created_at="2026-11-28T09:00:00Z",
        ),
        MonitoringSession(
            session_id=DEMO_SESSION_NIGHT_ID,
            drone_id="DRONE-SIM-02",
            name="[SIMULATED] Nighttime Perimeter Patrol — Bravo",
            source_type="simulated",
            status="completed",
            started_at="2026-11-28T23:30:00Z",
            ended_at="2026-11-28T23:55:00Z",
            is_simulated=True,
            created_at="2026-11-28T23:30:00Z",
        ),
    ]

    frames_and_detections: list[tuple[FrameRecord, list[ObjectDetection]]] = [
        (
            FrameRecord(
                frame_id="sim-frame-001",
                session_id=DEMO_SESSION_DAY_ID,
                frame_number=10,
                timestamp="2026-11-28T09:04:12Z",
                image_path=None,
                drone_id="DRONE-SIM-01",
                latitude=37.7749,
                longitude=-122.4194,
                altitude=35.0,
                zone="Main Gate",
                scene_description="[SIMULATED] Blue delivery truck stopped near Main Gate entry barrier.",
                processing_status="simulated_demo",
                created_at="2026-11-28T09:04:13Z",
            ),
            [
                ObjectDetection(
                    detection_id="sim-det-001",
                    frame_id="sim-frame-001",
                    object_label="truck",
                    confidence=0.94,
                    bbox=(120.0, 210.0, 460.0, 490.0),
                    attributes={"color": "blue", "simulated": True, "lighting": "daylight"},
                    created_at="2026-11-28T09:04:13Z",
                )
            ],
        ),
        (
            FrameRecord(
                frame_id="sim-frame-002",
                session_id=DEMO_SESSION_DAY_ID,
                frame_number=25,
                timestamp="2026-11-28T09:10:45Z",
                image_path=None,
                drone_id="DRONE-SIM-01",
                latitude=37.7752,
                longitude=-122.4188,
                altitude=32.5,
                zone="Warehouse",
                scene_description="[SIMULATED] Pedestrian walking along Warehouse loading bay.",
                processing_status="simulated_demo",
                created_at="2026-11-28T09:10:46Z",
            ),
            [
                ObjectDetection(
                    detection_id="sim-det-002",
                    frame_id="sim-frame-002",
                    object_label="person",
                    confidence=0.91,
                    bbox=(310.0, 180.0, 370.0, 390.0),
                    attributes={"vest": "high_vis", "simulated": True, "lighting": "daylight"},
                    created_at="2026-11-28T09:10:46Z",
                )
            ],
        ),
        (
            FrameRecord(
                frame_id="sim-frame-003",
                session_id=DEMO_SESSION_DAY_ID,
                frame_number=40,
                timestamp="2026-11-28T09:16:20Z",
                image_path=None,
                drone_id="DRONE-SIM-01",
                latitude=37.7745,
                longitude=-122.4201,
                altitude=40.0,
                zone="Parking Area",
                scene_description="[SIMULATED] Silver sedan parked in visitor Parking Area.",
                processing_status="simulated_demo",
                created_at="2026-11-28T09:16:21Z",
            ),
            [
                ObjectDetection(
                    detection_id="sim-det-003",
                    frame_id="sim-frame-003",
                    object_label="car",
                    confidence=0.89,
                    bbox=(220.0, 260.0, 410.0, 395.0),
                    attributes={"color": "silver", "simulated": True, "lighting": "daylight"},
                    created_at="2026-11-28T09:16:21Z",
                )
            ],
        ),
        (
            FrameRecord(
                frame_id="sim-frame-004",
                session_id=DEMO_SESSION_DAY_ID,
                frame_number=55,
                timestamp="2026-11-28T09:22:05Z",
                image_path=None,
                drone_id="DRONE-SIM-01",
                latitude=37.7750,
                longitude=-122.4193,
                altitude=34.0,
                zone="Main Gate",
                scene_description="[SIMULATED] White cargo truck departing through Main Gate outbound lane.",
                processing_status="simulated_demo",
                created_at="2026-11-28T09:22:06Z",
            ),
            [
                ObjectDetection(
                    detection_id="sim-det-004",
                    frame_id="sim-frame-004",
                    object_label="truck",
                    confidence=0.96,
                    bbox=(150.0, 190.0, 510.0, 470.0),
                    attributes={"color": "white", "direction": "outbound", "simulated": True},
                    created_at="2026-11-28T09:22:06Z",
                )
            ],
        ),
        (
            FrameRecord(
                frame_id="sim-frame-005",
                session_id=DEMO_SESSION_DAY_ID,
                frame_number=70,
                timestamp="2026-11-28T09:27:30Z",
                image_path=None,
                drone_id="DRONE-SIM-01",
                latitude=37.7756,
                longitude=-122.4182,
                altitude=38.0,
                zone="Service Road",
                scene_description="[SIMULATED] Maintenance truck moving slowly along east Service Road.",
                processing_status="simulated_demo",
                created_at="2026-11-28T09:27:31Z",
            ),
            [
                ObjectDetection(
                    detection_id="sim-det-005",
                    frame_id="sim-frame-005",
                    object_label="truck",
                    confidence=0.87,
                    bbox=(95.0, 230.0, 385.0, 430.0),
                    attributes={"color": "yellow", "simulated": True, "lighting": "daylight"},
                    created_at="2026-11-28T09:27:31Z",
                )
            ],
        ),
        (
            FrameRecord(
                frame_id="sim-frame-006",
                session_id=DEMO_SESSION_NIGHT_ID,
                frame_number=12,
                timestamp="2026-11-28T23:42:10Z",
                image_path=None,
                drone_id="DRONE-SIM-02",
                latitude=37.7753,
                longitude=-122.4189,
                altitude=28.0,
                zone="Warehouse",
                scene_description="[SIMULATED] Nighttime observation of person near Warehouse perimeter fence.",
                processing_status="simulated_demo",
                created_at="2026-11-28T23:42:11Z",
            ),
            [
                ObjectDetection(
                    detection_id="sim-det-006",
                    frame_id="sim-frame-006",
                    object_label="person",
                    confidence=0.82,
                    bbox=(275.0, 165.0, 340.0, 360.0),
                    attributes={"lighting": "nighttime", "thermal_assist": True, "simulated": True},
                    created_at="2026-11-28T23:42:11Z",
                )
            ],
        ),
    ]

    return sessions, frames_and_detections


def load_demo_data(repo: SQLiteRepository) -> DemoLoadResult:
    """Idempotently load the deterministic simulated dataset into SQLite."""
    repo.initialize()
    existing = [repo.get_session(sid) for sid in DEMO_SESSION_IDS]
    if all(s is not None for s in existing):
        return DemoLoadResult(
            already_loaded=True,
            sessions_inserted=0,
            frames_inserted=0,
            detections_inserted=0,
        )

    sessions, frames_and_detections = build_demo_dataset()
    sessions_inserted = 0
    frames_inserted = 0
    detections_inserted = 0

    for session in sessions:
        if repo.get_session(session.session_id) is None:
            repo.create_session(session)
            sessions_inserted += 1

    for frame, detections in frames_and_detections:
        if repo.get_frame_by_id(frame.frame_id) is None:
            repo.insert_frame_with_detections(frame, detections)
            frames_inserted += 1
            detections_inserted += len(detections)

    return DemoLoadResult(
        already_loaded=False,
        sessions_inserted=sessions_inserted,
        frames_inserted=frames_inserted,
        detections_inserted=detections_inserted,
    )


def reset_demo_data(repo: SQLiteRepository, reload: bool = False) -> DemoResetResult:
    """Safely delete all simulated demo data and optionally reload it."""
    repo.initialize()
    deleted_sessions = repo.delete_simulated_data()
    load_result = load_demo_data(repo) if reload else None
    return DemoResetResult(
        sessions_deleted=deleted_sessions,
        reloaded=reload,
        load_result=load_result,
    )
