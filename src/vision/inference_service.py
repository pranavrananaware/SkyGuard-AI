"""Batch object-detection inference, annotation, and persistence service."""

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
import time
from typing import Callable, Sequence

from src.database.models import ObjectDetection
from src.database.repository import SQLiteRepository
from src.vision.annotator import annotate_frame_image
from src.vision.detector import (
    COMPLETED_DETECTION_STATUS,
    FAILED_DETECTION_STATUS,
    PENDING_DETECTION_STATUS,
    PROCESSING_DETECTION_STATUS,
    VEHICLE_LABELS,
    DetectionResult,
    VisionDetector,
    filter_and_deduplicate_detections,
)
from src.vision.tracker import YOLOObjectTracker
from src.vision.yolo_detector import YOLODetector


@dataclass(frozen=True)
class FrameInferenceProgress:
    """Incremental per-frame progress snapshot emitted during session inference."""

    current_index: int
    total_frames: int
    frame_number: int
    timestamp: str
    frame_detections: tuple[DetectionResult, ...]
    cumulative_class_counts: dict[str, int]
    cumulative_total_detections: int
    unique_tracked_objects: int
    tracking_enabled: bool
    succeeded_count: int
    failed_count: int


@dataclass(frozen=True)
class DetectionBatchSummary:
    """Summary metrics from running object detection on a session's frames."""

    session_id: str
    model_name: str
    frames_processed: int
    succeeded_count: int
    failed_count: int
    total_detections: int
    person_count: int
    vehicle_count: int
    duration_sec: float
    tracking_enabled: bool = False
    unique_tracked_objects: int = 0
    class_counts: dict[str, int] = field(default_factory=dict)
    errors: tuple[str, ...] = ()


class DetectionInferenceService:
    """Runs a `VisionDetector` over stored session frames and persists results."""

    def __init__(
        self,
        repository: SQLiteRepository,
        detector: VisionDetector,
        annotated_dir: Path,
        confidence_threshold: float = 0.50,
        allowed_classes: Sequence[str] | None = None,
        uncertain_min_confidence: float | None = None,
        iou_threshold: float = 0.50,
        enable_tracking: bool = False,
        tracker_config: str = "bytetrack.yaml",
        tracker: YOLOObjectTracker | None = None,
    ) -> None:
        self.repository = repository
        self.detector = detector
        self.annotated_dir = annotated_dir
        self.confidence_threshold = float(confidence_threshold)
        self.allowed_classes = (
            tuple(c.strip() for c in allowed_classes if c.strip())
            if allowed_classes is not None
            else None
        )
        self.uncertain_min_confidence = uncertain_min_confidence
        self.iou_threshold = float(iou_threshold)
        self.enable_tracking = bool(enable_tracking)
        self.tracker_config = tracker_config
        if tracker is not None:
            self.tracker: YOLOObjectTracker | None = tracker
        elif self.enable_tracking and isinstance(detector, YOLODetector):
            self.tracker = YOLOObjectTracker(detector, tracker_config=tracker_config)
        else:
            self.tracker = None

    def process_session(
        self,
        session_id: str,
        max_frames: int | None = None,
        statuses: Sequence[str] = (PENDING_DETECTION_STATUS, FAILED_DETECTION_STATUS),
        progress_callback: Callable[[int, int], None] | None = None,
        frame_callback: Callable[[FrameInferenceProgress], None] | None = None,
    ) -> DetectionBatchSummary:
        """Run detection on matching frames in `session_id`, annotate, and persist."""
        start_perf = time.perf_counter()
        self.repository.initialize()

        target_frames = sorted(
            self.repository.get_frames_by_status(session_id, statuses),
            key=lambda f: f.frame_number,
        )
        if max_frames is not None and max_frames > 0:
            target_frames = target_frames[:max_frames]

        use_tracking = self.enable_tracking and self.tracker is not None
        if use_tracking and self.tracker is not None:
            self.tracker.reset()

        total = len(target_frames)
        succeeded = 0
        failed = 0
        total_detections = 0
        person_count = 0
        vehicle_count = 0
        cumulative_counts: Counter[str] = Counter()
        unique_track_ids: set[int] = set()
        errors: list[str] = []

        for idx, frame in enumerate(target_frames, start=1):
            frame_dets_for_cb: tuple[DetectionResult, ...] = ()
            self.repository.update_frame_detection_status(
                frame_id=frame.frame_id,
                processing_status=PROCESSING_DETECTION_STATUS,
            )

            try:
                if not frame.image_path:
                    raise FileNotFoundError(
                        f"Frame {frame.frame_id} has no image_path on disk."
                    )
                source_path = Path(frame.image_path)
                if use_tracking and self.tracker is not None:
                    raw_results = self.tracker.track_frame(
                        str(source_path),
                        session_id=session_id,
                        confidence_threshold=self.confidence_threshold,
                    )
                else:
                    raw_results = self.detector.detect(
                        str(source_path), confidence_threshold=self.confidence_threshold
                    )
                filtered_results = filter_and_deduplicate_detections(
                    raw_results,
                    allowed_classes=self.allowed_classes,
                    confidence_threshold=self.confidence_threshold,
                    uncertain_min_confidence=self.uncertain_min_confidence,
                    iou_threshold=self.iou_threshold,
                )

                now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                det_records: list[ObjectDetection] = []
                label_counts: Counter[str] = Counter()

                for det_idx, det in enumerate(filtered_results, start=1):
                    label_lower = det.label.lower()
                    if not det.is_uncertain:
                        label_counts[det.label] += 1
                        cumulative_counts[det.label] += 1
                        if det.track_id is not None:
                            unique_track_ids.add(det.track_id)
                        if label_lower == "person":
                            person_count += 1
                        elif label_lower in VEHICLE_LABELS:
                            vehicle_count += 1

                    det_records.append(
                        ObjectDetection(
                            detection_id=f"{frame.frame_id}-d{det_idx:03d}",
                            frame_id=frame.frame_id,
                            object_label=det.label,
                            confidence=det.confidence,
                            bbox=det.bbox_xyxy,
                            attributes={
                                "source": "vision_ai",
                                "simulated_telemetry": True,
                                "uncertain": det.is_uncertain,
                            },
                            model_name=det.model_name or self.detector.model_name,
                            class_id=det.class_id,
                            track_id=det.track_id,
                            detected_at=now_iso,
                            created_at=now_iso,
                        )
                    )

                annotated_path = (
                    self.annotated_dir / session_id / source_path.name
                )
                annotate_frame_image(source_path, annotated_path, filtered_results)

                summary_text = (
                    ", ".join(f"{cnt} {lbl}" for lbl, cnt in sorted(label_counts.items()))
                    if label_counts
                    else "no objects above threshold"
                )
                updated_desc = (
                    f"[SIMULATED TELEMETRY] Zone: {frame.zone} | "
                    f"AI ({self.detector.model_name}): {summary_text}"
                )

                self.repository.replace_detections_for_frame(
                    frame_id=frame.frame_id,
                    detections=det_records,
                    processing_status=COMPLETED_DETECTION_STATUS,
                    annotated_image_path=str(annotated_path),
                    detection_error=None,
                    scene_description=updated_desc,
                )
                succeeded += 1
                total_detections += len(det_records)
                frame_dets_for_cb = tuple(d for d in filtered_results if not d.is_uncertain)
            except Exception as exc:
                failed += 1
                err_msg = str(exc)
                errors.append(f"{frame.frame_id}: {err_msg}")
                self.repository.update_frame_detection_status(
                    frame_id=frame.frame_id,
                    processing_status=FAILED_DETECTION_STATUS,
                    detection_error=err_msg,
                )

            if progress_callback is not None:
                progress_callback(idx, total)
            if frame_callback is not None:
                frame_callback(
                    FrameInferenceProgress(
                        current_index=idx,
                        total_frames=total,
                        frame_number=frame.frame_number,
                        timestamp=frame.timestamp,
                        frame_detections=frame_dets_for_cb,
                        cumulative_class_counts=dict(sorted(cumulative_counts.items())),
                        cumulative_total_detections=sum(cumulative_counts.values()),
                        unique_tracked_objects=len(unique_track_ids),
                        tracking_enabled=use_tracking,
                        succeeded_count=succeeded,
                        failed_count=failed,
                    )
                )

        elapsed = round(time.perf_counter() - start_perf, 3)
        return DetectionBatchSummary(
            session_id=session_id,
            model_name=self.detector.model_name,
            frames_processed=total,
            succeeded_count=succeeded,
            failed_count=failed,
            total_detections=total_detections,
            person_count=person_count,
            vehicle_count=vehicle_count,
            duration_sec=elapsed,
            tracking_enabled=use_tracking,
            unique_tracked_objects=len(unique_track_ids),
            class_counts=dict(sorted(cumulative_counts.items())),
            errors=tuple(errors),
        )
