"""Video and frame processing package."""

from src.video.ingestion_service import IngestionResult, VideoIngestionService
from src.video.processor import (
    SUPPORTED_VIDEO_EXTENSIONS,
    ExtractedFrame,
    OpenCVVideoProcessor,
    VideoMetadata,
    VideoProcessor,
    VideoValidationError,
)

__all__ = [
    "ExtractedFrame",
    "IngestionResult",
    "OpenCVVideoProcessor",
    "SUPPORTED_VIDEO_EXTENSIONS",
    "VideoIngestionService",
    "VideoMetadata",
    "VideoProcessor",
    "VideoValidationError",
]
