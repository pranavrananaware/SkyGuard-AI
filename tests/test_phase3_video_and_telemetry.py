"""Phase 3 pytest suite for video ingestion, simulated telemetry, and detector interface."""

from pathlib import Path

import cv2
import numpy as np
import pytest

from src.config import AppConfig
from src.database.repository import SQLiteRepository
from src.indexing.search import FrameSearchQuery, SQLiteFrameSearchService
from src.telemetry.simulator import DeterministicTelemetrySimulator
from src.video.ingestion_service import VideoIngestionService
from src.video.processor import OpenCVVideoProcessor, VideoValidationError
from src.vision.detector import PENDING_DETECTION_STATUS, PendingVisionDetector


def _create_test_video(
    path: Path,
    fps: float = 10.0,
    duration_sec: float = 4.0,
    width: int = 320,
    height: int = 240,
) -> Path:
    """Programmatically generate a valid MP4 test video with OpenCV."""
    total_frames = int(fps * duration_sec)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (width, height))
    assert writer.isOpened(), "OpenCV VideoWriter failed to open test MP4."
    try:
        for idx in range(total_frames):
            frame = np.zeros((height, width, 3), dtype=np.uint8)
            frame[:, :, 0] = (idx * 6) % 255
            frame[:, :, 1] = 80
            cv2.putText(
                frame,
                f"F{idx}",
                (20, 120),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.0,
                (255, 255, 255),
                2,
            )
            writer.write(frame)
    finally:
        writer.release()
    return path


@pytest.fixture()
def test_config(tmp_path: Path) -> AppConfig:
    """Provide isolated AppConfig pointing to temporary directories and SQLite DB."""
    return AppConfig(
        sqlite_db_path=tmp_path / "phase3_test.db",
        extracted_frames_dir=tmp_path / "frames",
        uploaded_videos_dir=tmp_path / "uploads",
        max_frames_per_patrol=50,
        max_video_size_mb=50,
    )


def test_invalid_video_file_handling(tmp_path: Path) -> None:
    """Missing, unsupported, empty, and corrupted files must raise VideoValidationError."""
    processor = OpenCVVideoProcessor(max_video_size_mb=10)

    with pytest.raises(VideoValidationError):
        processor.extract_metadata(tmp_path / "does_not_exist.mp4")

    bad_ext = tmp_path / "notes.txt"
    bad_ext.write_text("not a video", encoding="utf-8")
    with pytest.raises(VideoValidationError):
        processor.extract_metadata(bad_ext)

    empty_mp4 = tmp_path / "empty.mp4"
    empty_mp4.write_bytes(b"")
    with pytest.raises(VideoValidationError):
        processor.extract_metadata(empty_mp4)

    corrupt_mp4 = tmp_path / "corrupt.mp4"
    corrupt_mp4.write_bytes(b"corrupted-video-bytes-12345")
    with pytest.raises(VideoValidationError):
        processor.extract_metadata(corrupt_mp4)


def test_video_metadata_and_interval_extraction(tmp_path: Path) -> None:
    """Metadata and frame extraction at 1s and 2s intervals must match expected counts/timestamps."""
    video_path = _create_test_video(tmp_path / "patrol.mp4", fps=10.0, duration_sec=4.0)
    processor = OpenCVVideoProcessor()

    meta = processor.extract_metadata(video_path)
    assert meta.filename == "patrol.mp4"
    assert meta.width == 320
    assert meta.height == 240
    assert meta.fps == pytest.approx(10.0, abs=0.5)
    assert meta.total_frames == 40
    assert meta.duration_sec == pytest.approx(4.0, abs=0.2)

    frames_1s = processor.extract_frames(
        video_path, output_dir=tmp_path / "out_1s", interval_sec=1.0, max_frames=50
    )
    assert len(frames_1s) == 4
    assert [f.frame_number for f in frames_1s] == [1, 2, 3, 4]
    assert [f.timestamp_sec for f in frames_1s] == [0.0, 1.0, 2.0, 3.0]
    assert all(f.image_path.is_file() for f in frames_1s)

    frames_2s = processor.extract_frames(
        video_path, output_dir=tmp_path / "out_2s", interval_sec=2.0, max_frames=50
    )
    assert len(frames_2s) == 2
    assert [f.timestamp_sec for f in frames_2s] == [0.0, 2.0]


def test_extraction_error_on_invalid_interval(tmp_path: Path) -> None:
    """Non-positive extraction intervals must fail cleanly."""
    video_path = _create_test_video(tmp_path / "patrol.mp4", fps=10.0, duration_sec=2.0)
    processor = OpenCVVideoProcessor()
    with pytest.raises(ValueError):
        processor.extract_frames(video_path, output_dir=tmp_path / "out", interval_sec=0.0)


def test_telemetry_continuity_and_zones() -> None:
    """Simulated telemetry must advance smoothly across frames and cover multiple zones."""
    sim = DeterministicTelemetrySimulator(route_id="perimeter_alpha")
    packets = [sim.packet_at(elapsed_sec=t, total_duration_sec=40.0) for t in range(0, 40, 2)]

    assert all(pkt.is_simulated for pkt in packets)
    zones = {pkt.zone for pkt in packets}
    assert len(zones) >= 2

    # Verify gradual step-to-step coordinate continuity (no random jumps)
    for prev, curr in zip(packets, packets[1:]):
        assert abs(curr.latitude - prev.latitude) < 0.005
        assert abs(curr.longitude - prev.longitude) < 0.005
        assert curr.battery_pct <= prev.battery_pct


def test_end_to_end_ingestion_persistence_and_duplicates(
    tmp_path: Path, test_config: AppConfig
) -> None:
    """Ingesting a video must persist session, frames, and telemetry, and handle duplicates."""
    video_path = _create_test_video(tmp_path / "gate_patrol.mp4", fps=10.0, duration_sec=4.0)
    repo = SQLiteRepository(test_config.sqlite_db_path)
    service = VideoIngestionService(repository=repo, config=test_config)

    res1 = service.ingest_video(video_path, interval_sec=2.0, route_id="perimeter_alpha")
    assert res1.status == "completed"
    assert res1.duplicate_skipped is False
    assert res1.frames_extracted == 2
    assert res1.telemetry_created == 2
    assert all(f.processing_status == PENDING_DETECTION_STATUS for f in res1.frame_records)
    assert all(Path(f.image_path).is_file() for f in res1.frame_records if f.image_path)

    # Verify session, frames, and telemetry in SQLite + searchable via Frame Explorer service
    session = repo.get_session(res1.session_id)
    assert session is not None
    assert session.is_simulated is True
    assert repo.count_frames_and_detections() == (2, 0)
    assert repo.count_telemetry() == 2

    search = SQLiteFrameSearchService(repo)
    found = search.search_frames(FrameSearchQuery(session_id=res1.session_id))
    assert found.total_count == 2

    # Repeated upload with default 'skip' strategy must not create duplicate records
    res2 = service.ingest_video(
        video_path, interval_sec=2.0, route_id="perimeter_alpha", duplicate_strategy="skip"
    )
    assert res2.status == "skipped_duplicate"
    assert res2.duplicate_skipped is True
    assert repo.count_frames_and_detections() == (2, 0)
    assert repo.count_telemetry() == 2

    # Reprocessing with 'replace' strategy replaces cleanly without inflating counts
    res3 = service.ingest_video(
        video_path, interval_sec=2.0, route_id="perimeter_alpha", duplicate_strategy="replace"
    )
    assert res3.status == "completed"
    assert repo.count_frames_and_detections() == (2, 0)
    assert repo.count_telemetry() == 2


def test_ingestion_handles_corrupt_video_gracefully(
    tmp_path: Path, test_config: AppConfig
) -> None:
    """Ingesting a corrupt video returns a failed IngestionResult without crashing."""
    bad_video = tmp_path / "broken.mp4"
    bad_video.write_bytes(b"not-valid-mp4")
    repo = SQLiteRepository(test_config.sqlite_db_path)
    service = VideoIngestionService(repository=repo, config=test_config)

    res = service.ingest_video(bad_video)
    assert res.status == "failed"
    assert res.error_message is not None
    assert repo.count_frames_and_detections() == (0, 0)


def test_pending_detector_interface_never_fabricates() -> None:
    """Phase 3 PendingVisionDetector must return no detections."""
    detector = PendingVisionDetector()
    assert detector.detect("nonexistent.jpg") == ()
