"""Vision AI and object detection package."""

from src.vision.annotator import annotate_frame_image
from src.vision.detector import (
    COMPLETED_DETECTION_STATUS,
    FAILED_DETECTION_STATUS,
    PENDING_DETECTION_STATUS,
    PROCESSING_DETECTION_STATUS,
    SECURITY_RELEVANT_CLASSES,
    VEHICLE_LABELS,
    DetectionResult,
    PendingVisionDetector,
    VisionDetector,
    compute_box_iou,
    filter_and_deduplicate_detections,
)
from src.vision.inference_service import DetectionBatchSummary, DetectionInferenceService
from src.vision.vlm import (
    DEFAULT_VLM_PROMPT,
    FrameDescriptionService,
    GeminiVLMProvider,
    OllamaVLMProvider,
    OpenAIVLMProvider,
    VLMDescriptionBatchSummary,
    VLMProvider,
    VLMProviderError,
    build_configured_vlm_provider,
    detect_yolo_vlm_disagreement,
)
from src.vision.yolo_detector import ModelLoadError, YOLODetector

__all__ = [
    "COMPLETED_DETECTION_STATUS",
    "DEFAULT_VLM_PROMPT",
    "DetectionBatchSummary",
    "DetectionInferenceService",
    "DetectionResult",
    "FAILED_DETECTION_STATUS",
    "FrameDescriptionService",
    "GeminiVLMProvider",
    "ModelLoadError",
    "OllamaVLMProvider",
    "OpenAIVLMProvider",
    "PENDING_DETECTION_STATUS",
    "PROCESSING_DETECTION_STATUS",
    "PendingVisionDetector",
    "SECURITY_RELEVANT_CLASSES",
    "VEHICLE_LABELS",
    "VLMDescriptionBatchSummary",
    "VLMProvider",
    "VLMProviderError",
    "VisionDetector",
    "YOLODetector",
    "annotate_frame_image",
    "build_configured_vlm_provider",
    "compute_box_iou",
    "detect_yolo_vlm_disagreement",
    "filter_and_deduplicate_detections",
]
