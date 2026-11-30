"""End-to-end video and simulated telemetry ingestion service."""

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Literal

from src.config import AppConfig, get_config
from src.database.models import FrameRecord, MonitoringSession
from src.database.repository import SQLiteRepository
from src.telemetry.models import TelemetryRecord
from src.telemetry.simulator import DeterministicTelemetrySimulator
from src.video.processor import (
    ExtractedFrame,
    OpenCVVideoProcessor,
    VideoMetadata,
    VideoValidationError,
)
from src.vision.detector import PENDING_DETECTION_STATUS


@dataclass(frozen=True)
class IngestionResult:
    """Structured summary of a video + telemetry ingestion run."""

    session_id: str
    status: Literal["completed", "skipped_duplicate", "failed"]
    duplicate_skipped: bool
    metadata: VideoMetadata | None
    frames_extracted: int
    telemetry_created: int
    extracted_frames: tuple[ExtractedFrame, ...] = ()
    frame_records: tuple[FrameRecord, ...] = ()
    telemetry_records: tuple[TelemetryRecord, ...] = ()
    error_message: str | None = None


class VideoIngestionService:
    """Coordinates video frame extraction, simulated telemetry, and SQLite persistence."""

    def __init__(
        self,
        repository: SQLiteRepository,
        config: AppConfig | None = None,
        processor: OpenCVVideoProcessor | None = None,
    ) -> None:
        self.repository = repository
        self.config = config or get_config()
        self.processor = processor or OpenCVVideoProcessor(
            max_video_size_mb=self.config.max_video_size_mb
        )

    @staticmethod
    def build_session_id(file_hash: str, interval_sec: float, route_id: str) -> str:
        """Generate a deterministic session ID for duplicate detection on repeated uploads."""
        interval_tag = f"{interval_sec:.2f}".replace(".", "_")
        return f"vid-{file_hash[:12]}-{interval_tag}s-{route_id}"

    def ingest_video(
        self,
        video_path: Path,
        interval_sec: float = 2.0,
        route_id: str = "perimeter_alpha",
        drone_id: str = "DRONE-SIM-01",
        max_frames: int | None = None,
        duplicate_strategy: Literal["skip", "replace"] = "skip",
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> IngestionResult:
        """Validate, extract frames, generate simulated telemetry, and persist to SQLite."""
        self.repository.initialize()
        max_allowed_frames = max_frames or self.config.max_frames_per_patrol

        try:
            metadata = self.processor.extract_metadata(video_path)
        except (VideoValidationError, ValueError, OSError) as exc:
            return IngestionResult(
                session_id="",
                status="failed",
                duplicate_skipped=False,
                metadata=None,
                frames_extracted=0,
                telemetry_created=0,
                error_message=str(exc),
            )

        session_id = self.build_session_id(metadata.file_hash, interval_sec, route_id)
        existing_session = self.repository.get_session(session_id)

        if existing_session is not None:
            if duplicate_strategy == "skip":
                existing_frames = self.repository.get_frames_by_session(session_id)
                existing_tel = self.repository.get_telemetry_by_session(session_id)
                return IngestionResult(
                    session_id=session_id,
                    status="skipped_duplicate",
                    duplicate_skipped=True,
                    metadata=metadata,
                    frames_extracted=len(existing_frames),
                    telemetry_created=len(existing_tel),
                    frame_records=tuple(existing_frames),
                    telemetry_records=tuple(existing_tel),
                )
            self.repository.delete_session(session_id)

        output_dir = self.config.extracted_frames_dir / session_id
        try:
            extracted = self.processor.extract_frames(
                video_path=video_path,
                output_dir=output_dir,
                interval_sec=interval_sec,
                max_frames=max_allowed_frames,
                progress_callback=progress_callback,
            )
        except (VideoValidationError, ValueError, OSError) as exc:
            return IngestionResult(
                session_id=session_id,
                status="failed",
                duplicate_skipped=False,
                metadata=metadata,
                frames_extracted=0,
                telemetry_created=0,
                error_message=str(exc),
            )

        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        simulator = DeterministicTelemetrySimulator(
            drone_id=drone_id,
            route_id=route_id,
            start_time=now_dt,
            step_interval_sec=interval_sec,
        )

        session = MonitoringSession(
            session_id=session_id,
            drone_id=drone_id,
            name=f"[SIMULATED TELEMETRY] {metadata.filename} ({interval_sec:.1f}s)",
            source_type="video_file",
            status="completed",
            started_at=now_iso,
            ended_at=now_iso,
            is_simulated=True,
            created_at=now_iso,
        )
        self.repository.create_session(session)

        frame_records: list[FrameRecord] = []
        telemetry_records: list[TelemetryRecord] = []

        for item in extracted:
            frame_id = f"{session_id}-f{item.frame_number:04d}"
            telemetry_id = f"{session_id}-t{item.frame_number:04d}"
            tel_record = simulator.build_record(
                telemetry_id=telemetry_id,
                session_id=session_id,
                frame_id=frame_id,
                elapsed_sec=item.timestamp_sec,
                total_duration_sec=metadata.duration_sec,
                created_at=now_iso,
            )
            frame_record = FrameRecord(
                frame_id=frame_id,
                session_id=session_id,
                frame_number=item.frame_number,
                timestamp=tel_record.timestamp,
                image_path=str(item.image_path),
                drone_id=drone_id,
                latitude=tel_record.latitude,
                longitude=tel_record.longitude,
                altitude=tel_record.altitude,
                zone=tel_record.zone,
                scene_description=(
                    f"[SIMULATED TELEMETRY] Video '{metadata.filename}' @ "
                    f"{item.timestamp_sec:.2f}s | Zone: {tel_record.zone} | "
                    f"Status: {PENDING_DETECTION_STATUS}"
                ),
                processing_status=PENDING_DETECTION_STATUS,
                created_at=now_iso,
            )
            self.repository.insert_frame_and_telemetry(frame_record, tel_record)
            frame_records.append(frame_record)
            telemetry_records.append(tel_record)

        return IngestionResult(
            session_id=session_id,
            status="completed",
            duplicate_skipped=False,
            metadata=metadata,
            frames_extracted=len(frame_records),
            telemetry_created=len(telemetry_records),
            extracted_frames=tuple(extracted),
            frame_records=tuple(frame_records),
            telemetry_records=tuple(telemetry_records),
        )
