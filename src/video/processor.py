"""OpenCV-based video validation, metadata extraction, and frame sampling."""

from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Callable, Protocol

import cv2

SUPPORTED_VIDEO_EXTENSIONS: frozenset[str] = frozenset({".mp4", ".avi", ".mov", ".mkv"})


class VideoValidationError(ValueError):
    """Raised when an uploaded or local video fails validation."""


@dataclass(frozen=True)
class VideoMetadata:
    """Technical metadata extracted from a validated video file."""

    filename: str
    file_hash: str
    file_size_bytes: int
    duration_sec: float
    fps: float
    total_frames: int
    width: int
    height: int

    @property
    def resolution_str(self) -> str:
        return f"{self.width}x{self.height}"


@dataclass(frozen=True)
class ExtractedFrame:
    """Metadata and saved image path for a single sampled video frame."""

    frame_number: int
    source_frame_index: int
    timestamp_sec: float
    image_path: Path


class VideoProcessor(Protocol):
    """Interface for validating and sampling frames from patrol videos."""

    def extract_metadata(self, video_path: Path) -> VideoMetadata:
        """Validate and read video metadata."""
        ...

    def extract_frames(
        self,
        video_path: Path,
        output_dir: Path,
        interval_sec: float,
        max_frames: int,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> list[ExtractedFrame]:
        """Extract frames at `interval_sec` and save them to `output_dir`."""
        ...


def compute_file_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a file in chunks."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class OpenCVVideoProcessor:
    """Concrete VideoProcessor implemented with OpenCV."""

    def __init__(self, max_video_size_mb: int = 200) -> None:
        self.max_video_size_bytes = max(1, max_video_size_mb) * 1024 * 1024

    def validate_video_file(self, video_path: Path) -> None:
        """Validate file existence, extension, size limit, and OpenCV readability."""
        if not video_path.exists() or not video_path.is_file():
            raise VideoValidationError(f"Video file does not exist: {video_path}")

        ext = video_path.suffix.lower()
        if ext not in SUPPORTED_VIDEO_EXTENSIONS:
            allowed = ", ".join(sorted(SUPPORTED_VIDEO_EXTENSIONS))
            raise VideoValidationError(
                f"Unsupported video format {ext!r}. Supported formats: {allowed}"
            )

        size_bytes = video_path.stat().st_size
        if size_bytes <= 0:
            raise VideoValidationError("Video file is empty (0 bytes).")
        if size_bytes > self.max_video_size_bytes:
            limit_mb = self.max_video_size_bytes // (1024 * 1024)
            raise VideoValidationError(
                f"Video file exceeds maximum allowed size of {limit_mb} MB."
            )

    def extract_metadata(self, video_path: Path) -> VideoMetadata:
        """Read and validate video properties via OpenCV."""
        self.validate_video_file(video_path)
        cap = cv2.VideoCapture(str(video_path))
        try:
            if not cap.isOpened():
                raise VideoValidationError(
                    f"OpenCV could not open video file: {video_path.name}"
                )

            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

            if fps <= 0 or total_frames <= 0 or width <= 0 or height <= 0:
                raise VideoValidationError(
                    f"Video file {video_path.name!r} has invalid stream metadata "
                    f"(fps={fps}, frames={total_frames}, resolution={width}x{height})."
                )

            # Verify at least one frame can be decoded
            ok, _ = cap.read()
            if not ok:
                raise VideoValidationError(
                    f"Video file {video_path.name!r} contains no readable frames."
                )

            duration_sec = round(total_frames / fps, 3)
            return VideoMetadata(
                filename=video_path.name,
                file_hash=compute_file_sha256(video_path),
                file_size_bytes=video_path.stat().st_size,
                duration_sec=duration_sec,
                fps=round(fps, 3),
                total_frames=total_frames,
                width=width,
                height=height,
            )
        finally:
            cap.release()

    def extract_frames(
        self,
        video_path: Path,
        output_dir: Path,
        interval_sec: float = 2.0,
        max_frames: int = 300,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> list[ExtractedFrame]:
        """Sample frames every `interval_sec` seconds and save JPEGs to `output_dir`."""
        if interval_sec <= 0:
            raise ValueError("interval_sec must be greater than 0.")
        if max_frames <= 0:
            raise ValueError("max_frames must be greater than 0.")

        metadata = self.extract_metadata(video_path)
        output_dir.mkdir(parents=True, exist_ok=True)

        step_frames = max(1, int(round(metadata.fps * interval_sec)))
        target_indices = list(range(0, metadata.total_frames, step_frames))[:max_frames]
        total_targets = len(target_indices)

        extracted: list[ExtractedFrame] = []
        cap = cv2.VideoCapture(str(video_path))
        try:
            if not cap.isOpened():
                raise VideoValidationError(
                    f"OpenCV could not reopen video file: {video_path.name}"
                )

            for seq_idx, frame_idx in enumerate(target_indices, start=1):
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
                ok, frame_bgr = cap.read()
                if not ok or frame_bgr is None:
                    continue

                timestamp_sec = round(frame_idx / metadata.fps, 3)
                filename = f"frame_{seq_idx:04d}_{timestamp_sec:.2f}s.jpg"
                out_path = output_dir / filename
                written = cv2.imwrite(str(out_path), frame_bgr)
                if not written:
                    raise OSError(f"Failed to write extracted frame to {out_path}")

                extracted.append(
                    ExtractedFrame(
                        frame_number=seq_idx,
                        source_frame_index=frame_idx,
                        timestamp_sec=timestamp_sec,
                        image_path=out_path,
                    )
                )
                if progress_callback is not None:
                    progress_callback(seq_idx, total_targets)
        finally:
            cap.release()

        if not extracted:
            raise VideoValidationError(
                f"No frames could be extracted from {video_path.name!r}."
            )
        return extracted
