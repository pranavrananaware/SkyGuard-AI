"""Phase 2 pytest suite for SQLite persistence, Pydantic models, search, and demo data."""

from pathlib import Path
import sqlite3

from pydantic import ValidationError
import pytest

from src.database.models import FrameRecord, MonitoringSession, ObjectDetection
from src.database.repository import SQLiteRepository
from src.indexing.demo_data import (
    DEMO_SESSION_DAY_ID,
    load_demo_data,
    reset_demo_data,
)
from src.indexing.search import FrameSearchQuery, SQLiteFrameSearchService


@pytest.fixture()
def temp_repo(tmp_path: Path) -> SQLiteRepository:
    """Provide an initialized SQLiteRepository backed by a temporary database."""
    db_file = tmp_path / "test_skyguard.db"
    repo = SQLiteRepository(db_path=db_file)
    repo.initialize()
    return repo


def _make_session(session_id: str = "sess-1", is_simulated: bool = False) -> MonitoringSession:
    return MonitoringSession(
        session_id=session_id,
        drone_id="DRONE-01",
        name="Test Patrol",
        source_type="simulated" if is_simulated else "video_file",
        status="active",
        started_at="2026-11-28T08:00:00Z",
        is_simulated=is_simulated,
        created_at="2026-11-28T08:00:00Z",
    )


def _make_frame(
    frame_id: str = "frame-1",
    session_id: str = "sess-1",
    frame_number: int = 1,
    timestamp: str = "2026-11-28T08:05:00Z",
    zone: str = "Main Gate",
    description: str = "Blue truck at gate",
) -> FrameRecord:
    return FrameRecord(
        frame_id=frame_id,
        session_id=session_id,
        frame_number=frame_number,
        timestamp=timestamp,
        image_path=None,
        drone_id="DRONE-01",
        latitude=37.7749,
        longitude=-122.4194,
        altitude=30.0,
        zone=zone,
        scene_description=description,
        processing_status="processed",
        created_at="2026-11-28T08:05:01Z",
    )


def _make_detection(
    detection_id: str = "det-1",
    frame_id: str = "frame-1",
    label: str = "truck",
    confidence: float = 0.92,
) -> ObjectDetection:
    return ObjectDetection(
        detection_id=detection_id,
        frame_id=frame_id,
        object_label=label,
        confidence=confidence,
        bbox=(10.0, 20.0, 100.0, 200.0),
        attributes={"color": "blue"},
        created_at="2026-11-28T08:05:01Z",
    )


def test_database_initialization_and_table_creation(temp_repo: SQLiteRepository) -> None:
    """Database initialization must create all 6 expected tables and health check passes."""
    assert temp_repo.health_check() is True
    with temp_repo.connect() as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table';"
        ).fetchall()
    table_names = {row["name"] for row in rows}
    expected = {
        "monitoring_sessions",
        "telemetry",
        "frames",
        "detections",
        "security_events",
        "alerts",
    }
    assert expected.issubset(table_names)


def test_session_frame_and_detection_crud(temp_repo: SQLiteRepository) -> None:
    """Sessions, frames, and detections should persist and retrieve accurately."""
    session = _make_session()
    temp_repo.create_session(session)
    assert temp_repo.get_session("sess-1") == session

    frame = _make_frame()
    det = _make_detection()
    temp_repo.insert_frame(frame)
    temp_repo.insert_detections("frame-1", [det])

    retrieved_frame = temp_repo.get_frame_by_id("frame-1")
    assert retrieved_frame == frame

    session_frames = temp_repo.get_frames_by_session("sess-1")
    assert session_frames == [frame]

    dets = temp_repo.get_detections_by_frame("frame-1")
    assert dets == [det]

    composite = temp_repo.get_frame_with_detections("frame-1")
    assert composite is not None
    assert composite.frame == frame
    assert composite.detections == [det]

    assert temp_repo.count_frames_and_detections() == (1, 1)


def test_persistence_across_repository_restarts(tmp_path: Path) -> None:
    """Data written by one repository instance must be readable by a new instance."""
    db_file = tmp_path / "restart_test.db"
    repo1 = SQLiteRepository(db_path=db_file)
    repo1.initialize()
    repo1.create_session(_make_session())
    repo1.insert_frame_with_detections(_make_frame(), [_make_detection()])

    repo2 = SQLiteRepository(db_path=db_file)
    assert repo2.health_check() is True
    assert repo2.count_frames_and_detections() == (1, 1)
    assert repo2.get_frame_with_detections("frame-1") is not None


def test_foreign_key_constraints_enforced(temp_repo: SQLiteRepository) -> None:
    """Inserting a frame for a missing session or detection for a missing frame must fail."""
    with pytest.raises(sqlite3.IntegrityError):
        temp_repo.insert_frame(_make_frame(session_id="missing-session"))

    with pytest.raises(sqlite3.IntegrityError):
        temp_repo.insert_detections("missing-frame", [_make_detection(frame_id="missing-frame")])


def test_confidence_and_timestamp_validation() -> None:
    """Pydantic models must reject out-of-range confidence and invalid timestamps."""
    with pytest.raises(ValidationError):
        _make_detection(confidence=1.2)

    with pytest.raises(ValidationError):
        _make_detection(confidence=-0.1)

    with pytest.raises(ValidationError):
        _make_frame(timestamp="not-a-timestamp")


def test_list_frames_with_pagination(temp_repo: SQLiteRepository) -> None:
    """Repository pagination should return deterministic non-overlapping slices."""
    temp_repo.create_session(_make_session())
    for i in range(5):
        fid = f"frame-{i}"
        temp_repo.insert_frame_with_detections(
            _make_frame(frame_id=fid, frame_number=i, timestamp=f"2026-11-28T08:0{i}:00Z"),
            [_make_detection(detection_id=f"det-{i}", frame_id=fid)],
        )

    page1 = temp_repo.list_frames_with_detections(limit=2, offset=0)
    page2 = temp_repo.list_frames_with_detections(limit=2, offset=2)
    assert len(page1) == 2
    assert len(page2) == 2
    assert {item.frame.frame_id for item in page1}.isdisjoint(
        {item.frame.frame_id for item in page2}
    )


def test_demo_data_load_duplicate_prevention_and_reset(temp_repo: SQLiteRepository) -> None:
    """Demo data should load once, prevent duplicates, and reset cleanly."""
    first = load_demo_data(temp_repo)
    assert first.already_loaded is False
    assert first.sessions_inserted == 2
    assert first.frames_inserted == 6
    assert first.detections_inserted == 6
    assert temp_repo.count_frames_and_detections() == (6, 6)

    second = load_demo_data(temp_repo)
    assert second.already_loaded is True
    assert second.frames_inserted == 0
    assert temp_repo.count_frames_and_detections() == (6, 6)

    reset_res = reset_demo_data(temp_repo, reload=False)
    assert reset_res.sessions_deleted == 2
    assert temp_repo.count_frames_and_detections() == (0, 0)


def test_search_service_filters_and_pagination(temp_repo: SQLiteRepository) -> None:
    """Search service should support object, zone, session, timestamp, keyword, combined, and pagination."""
    load_demo_data(temp_repo)
    search = SQLiteFrameSearchService(temp_repo)

    # Search by object label
    trucks = search.search_frames(FrameSearchQuery(object_label="truck"))
    assert trucks.total_count == 3

    # Search by zone
    warehouse = search.search_frames(FrameSearchQuery(zone="Warehouse"))
    assert warehouse.total_count == 2

    # Search by session ID
    day_session = search.search_frames(FrameSearchQuery(session_id=DEMO_SESSION_DAY_ID))
    assert day_session.total_count == 5

    # Search by timestamp range (nighttime observation only)
    night_obs = search.search_frames(
        FrameSearchQuery(
            start_timestamp="2026-11-28T23:00:00Z",
            end_timestamp="2026-11-28T23:59:59Z",
        )
    )
    assert night_obs.total_count == 1
    assert night_obs.results[0].detections[0].object_label == "person"

    # Search by scene-description keyword
    blue_matches = search.search_frames(FrameSearchQuery(keyword="blue"))
    assert blue_matches.total_count == 1
    assert blue_matches.results[0].frame.zone == "Main Gate"

    # Combined filters: trucks near Main Gate
    main_gate_trucks = search.search_frames(
        FrameSearchQuery(object_label="truck", zone="Main Gate")
    )
    assert main_gate_trucks.total_count == 2

    # Pagination
    p1 = search.search_frames(FrameSearchQuery(object_label="truck", limit=2, offset=0))
    p2 = search.search_frames(FrameSearchQuery(object_label="truck", limit=2, offset=2))
    assert p1.total_count == 3
    assert len(p1.results) == 2
    assert len(p2.results) == 1

    # Empty result handling
    empty = search.search_frames(FrameSearchQuery(object_label="helicopter"))
    assert empty.total_count == 0
    assert empty.results == []

    # Invalid filter handling
    with pytest.raises(ValueError):
        FrameSearchQuery(
            start_timestamp="2026-11-28T12:00:00Z",
            end_timestamp="2026-11-28T08:00:00Z",
        )
