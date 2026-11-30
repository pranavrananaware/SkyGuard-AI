"""Centralized configuration for SkyGuard AI."""

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class AppConfig:
    """Application-wide configuration loaded from environment variables."""

    app_name: str = os.getenv("APP_NAME", "SkyGuard AI")
    app_env: str = os.getenv("APP_ENV", "development")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    sqlite_db_path: Path = BASE_DIR / (
        os.getenv("SQLITE_DB_PATH", "").strip() or "data/skyguard.db"
    )
    extracted_frames_dir: Path = BASE_DIR / (
        os.getenv("EXTRACTED_FRAMES_DIR", "").strip() or "data/frames"
    )
    uploaded_videos_dir: Path = BASE_DIR / (
        os.getenv("UPLOADED_VIDEOS_DIR", "").strip() or "data/uploads"
    )
    annotated_frames_dir: Path = BASE_DIR / (
        os.getenv("ANNOTATED_FRAMES_DIR", "").strip() or "data/annotated"
    )
    frame_sample_fps: float = float(os.getenv("FRAME_SAMPLE_FPS", "1.0"))
    default_frame_interval_sec: float = float(
        os.getenv("DEFAULT_FRAME_INTERVAL_SEC", "0.5")
    )
    max_frames_per_patrol: int = int(os.getenv("MAX_FRAMES_PER_PATROL", "300"))
    max_video_size_mb: int = int(os.getenv("MAX_VIDEO_SIZE_MB", "200"))
    vision_model_name: str = os.getenv("VISION_MODEL_NAME", "").strip() or "yolov8s.pt"
    detection_confidence_threshold: float = float(
        os.getenv("DETECTION_CONFIDENCE_THRESHOLD", "0.50")
    )
    detection_nms_iou_threshold: float = float(
        os.getenv("DETECTION_NMS_IOU_THRESHOLD", "0.50")
    )
    detection_imgsz: int = int(os.getenv("DETECTION_IMGSZ", "800"))
    enable_object_tracking: bool = os.getenv("ENABLE_OBJECT_TRACKING", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    tracker_config: str = os.getenv("TRACKER_CONFIG", "botsort.yaml").strip() or "botsort.yaml"
    max_detection_frames: int = int(os.getenv("MAX_DETECTION_FRAMES", "100"))
    restricted_zones: tuple[str, ...] = tuple(
        z.strip()
        for z in os.getenv(
            "RESTRICTED_ZONES", "Main Gate,Warehouse,North Fence,Loading Dock"
        ).split(",")
        if z.strip()
    )
    operating_hours_start: str = os.getenv("OPERATING_HOURS_START", "06:00").strip() or "06:00"
    operating_hours_end: str = os.getenv("OPERATING_HOURS_END", "20:00").strip() or "20:00"
    operating_timezone: str = os.getenv("OPERATING_TIMEZONE", "UTC").strip() or "UTC"
    llm_provider: str = os.getenv("LLM_PROVIDER", "auto").strip().lower() or "auto"
    llm_model: str = os.getenv("LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "").strip()
    google_api_key: str = os.getenv("GOOGLE_API_KEY", "").strip()
    vlm_provider: str = os.getenv("VLM_PROVIDER", "auto").strip().lower() or "auto"
    vlm_model: str = os.getenv("VLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip() or "http://localhost:11434"
    vlm_sample_every_n: int = int(os.getenv("VLM_SAMPLE_EVERY_N", "3"))
    vlm_max_frames: int = int(os.getenv("VLM_MAX_FRAMES", "10"))


def get_config() -> AppConfig:
    """Return the active application configuration."""
    return AppConfig()
