"""Vision AI detection interface, class filtering, and NMS deduplication helpers."""

from dataclasses import dataclass
from typing import Protocol, Sequence

PENDING_DETECTION_STATUS = "pending_detection"
PROCESSING_DETECTION_STATUS = "processing"
COMPLETED_DETECTION_STATUS = "completed"
FAILED_DETECTION_STATUS = "failed"

SECURITY_RELEVANT_CLASSES: tuple[str, ...] = (
    "person",
    "car",
    "truck",
    "bus",
    "motorcycle",
    "bicycle",
)

VEHICLE_LABELS: frozenset[str] = frozenset(
    {"car", "truck", "bus", "motorcycle", "bicycle"}
)


@dataclass(frozen=True)
class DetectionResult:
    """Represents a single object detection on a video frame."""

    label: str
    confidence: float
    bbox_xyxy: tuple[float, float, float, float] | None = None
    class_id: int | None = None
    model_name: str | None = None
    is_uncertain: bool = False
    track_id: int | None = None


class VisionDetector(Protocol):
    """Interface for plugging in YOLO or another custom aerial vision model."""

    @property
    def model_name(self) -> str:
        """Human-readable identifier of the underlying vision model."""
        ...

    def detect(
        self, frame_path: str, confidence_threshold: float | None = None
    ) -> Sequence[DetectionResult]:
        """Run vision inference on a frame image and return detections."""
        ...


class PendingVisionDetector:
    """No-op detector used when only frame extraction is requested."""

    @property
    def model_name(self) -> str:
        return "none (pending_detection)"

    def detect(
        self, frame_path: str, confidence_threshold: float | None = None
    ) -> Sequence[DetectionResult]:
        """Return no detections when AI inference is not enabled."""
        return ()


def compute_box_iou(
    box_a: tuple[float, float, float, float],
    box_b: tuple[float, float, float, float],
) -> float:
    """Compute Intersection-over-Union (IoU) for two `(x1, y1, x2, y2)` boxes."""
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b

    inter_x1 = max(ax1, bx1)
    inter_y1 = max(ay1, by1)
    inter_x2 = min(ax2, bx2)
    inter_y2 = min(ay2, by2)

    inter_w = max(0.0, inter_x2 - inter_x1)
    inter_h = max(0.0, inter_y2 - inter_y1)
    inter_area = inter_w * inter_h
    if inter_area <= 0.0:
        return 0.0

    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter_area
    return inter_area / union if union > 0.0 else 0.0


def filter_and_deduplicate_detections(
    detections: Sequence[DetectionResult],
    allowed_classes: Sequence[str] | None = None,
    confidence_threshold: float = 0.50,
    uncertain_min_confidence: float | None = None,
    iou_threshold: float = 0.50,
) -> list[DetectionResult]:
    """Filter by allowed classes and confidence, and suppress overlapping duplicates.

    Detections in `[uncertain_min_confidence, confidence_threshold)` are preserved
    with their original class label and tagged `is_uncertain=True` rather than
    being relabeled.
    """
    allowed_set = (
        {c.strip().lower() for c in allowed_classes if c.strip()}
        if allowed_classes is not None
        else None
    )
    min_conf = (
        min(confidence_threshold, uncertain_min_confidence)
        if uncertain_min_confidence is not None
        else confidence_threshold
    )

    filtered: list[DetectionResult] = []
    for det in detections:
        if allowed_set is not None and det.label.strip().lower() not in allowed_set:
            continue
        if det.confidence < min_conf:
            continue
        is_uncertain = det.confidence < confidence_threshold
        filtered.append(
            DetectionResult(
                label=det.label,
                confidence=det.confidence,
                bbox_xyxy=det.bbox_xyxy,
                class_id=det.class_id,
                model_name=det.model_name,
                is_uncertain=is_uncertain,
                track_id=det.track_id,
            )
        )

    # Sort highest confidence first and suppress overlapping duplicates (NMS)
    ordered = sorted(filtered, key=lambda d: d.confidence, reverse=True)
    kept: list[DetectionResult] = []
    for candidate in ordered:
        if candidate.bbox_xyxy is None:
            kept.append(candidate)
            continue
        overlaps = any(
            existing.bbox_xyxy is not None
            and compute_box_iou(candidate.bbox_xyxy, existing.bbox_xyxy) >= iou_threshold
            for existing in kept
        )
        if not overlaps:
            kept.append(candidate)

    return kept
