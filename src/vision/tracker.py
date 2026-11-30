"""Modular ByteTrack object tracking and session tracking analytics for SkyGuard AI."""

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from src.database.models import FrameRecord, ObjectDetection
from src.vision.detector import DetectionResult, filter_and_deduplicate_detections
from src.vision.yolo_detector import YOLODetector

TRACKING_DISCLAIMER = (
    "Track IDs represent algorithmic ByteTrack associations across consecutive frames "
    "and can reset or switch under occlusion; they do not establish physical or individual identity."
)


@dataclass(frozen=True)
class TrackSummary:
    """Per-track lifecycle summary across a video monitoring session."""

    track_id: int
    object_label: str
    frame_count: int
    first_seen: str
    last_seen: str
    first_frame_number: int
    last_frame_number: int
    frame_numbers: tuple[int, ...]
    max_confidence: float
    session_id: str = ""
    min_confidence: float = 0.0
    avg_confidence: float = 0.0
    bboxes: tuple[tuple[float, float, float, float] | None, ...] = ()
    frame_ids: tuple[str, ...] = ()
    annotated_image_paths: tuple[str | None, ...] = ()


@dataclass(frozen=True)
class SessionTrackingAnalytics:
    """Aggregated tracking statistics for a monitoring session."""

    session_id: str
    unique_track_count: int
    total_tracked_detections: int
    tracks: tuple[TrackSummary, ...]
    disclaimer: str = TRACKING_DISCLAIMER


def _build_tracker_instance(tracker_config: str) -> Any:
    """Create a fresh Ultralytics `BOTSORT` or `BYTETracker` from a tracker YAML config."""
    import ultralytics
    from ultralytics.trackers.bot_sort import BOTSORT
    from ultralytics.trackers.byte_tracker import BYTETracker
    from ultralytics.utils import IterableSimpleNamespace, YAML

    cfg_path = Path(tracker_config)
    if not cfg_path.is_file():
        cfg_path = Path(ultralytics.__file__).parent / "cfg" / "trackers" / tracker_config
    cfg_dict = YAML.load(cfg_path)
    tracker_type = str(cfg_dict.get("tracker_type", "bytetrack")).strip().lower()
    args = IterableSimpleNamespace(**cfg_dict)
    if tracker_type == "botsort":
        return BOTSORT(args=args)
    return BYTETracker(args=args)


def _build_bytetrack_instance(tracker_config: str) -> Any:
    """Backward-compatible alias for `_build_tracker_instance`."""
    return _build_tracker_instance(tracker_config)


class YOLOObjectTracker:
    """Wraps a `YOLODetector` to run Ultralytics ByteTrack without dropping unassociated detections."""

    def __init__(
        self,
        detector: YOLODetector,
        tracker_config: str = "bytetrack.yaml",
    ) -> None:
        self.detector = detector
        self.tracker_config = tracker_config.strip() or "bytetrack.yaml"
        self._active_session_id: str | None = None
        self._byte_tracker: Any = None

    @property
    def model_name(self) -> str:
        return self.detector.model_name

    def reset(self) -> None:
        """Reset ByteTrack state so track IDs never leak between video sessions."""
        self._active_session_id = None
        if self._byte_tracker is not None and hasattr(self._byte_tracker, "reset"):
            self._byte_tracker.reset()
        self._byte_tracker = None

        model = self.detector._model
        if model is None:
            return
        predictor = getattr(model, "predictor", None)
        if predictor is not None:
            trackers = getattr(predictor, "trackers", None)
            if isinstance(trackers, list):
                for trk in trackers:
                    if hasattr(trk, "reset"):
                        trk.reset()
                trackers.clear()
            try:
                model.predictor = None
            except Exception:
                pass

    def _get_or_create_tracker(self) -> Any:
        if self._byte_tracker is None:
            self._byte_tracker = _build_bytetrack_instance(self.tracker_config)
        return self._byte_tracker

    def track_frame(
        self,
        frame_path: str,
        session_id: str | None = None,
        confidence_threshold: float | None = None,
    ) -> list[DetectionResult]:
        """Run YOLO detection + ByteTrack association, retaining all valid detections."""
        image_file = Path(frame_path)
        if not image_file.is_file():
            raise FileNotFoundError(f"Frame image not found: {frame_path}")

        if session_id is not None and session_id != self._active_session_id:
            self.reset()
            self._active_session_id = session_id

        threshold = (
            self.detector.confidence_threshold
            if confidence_threshold is None
            else float(confidence_threshold)
        )
        if not 0.0 <= threshold <= 1.0:
            raise ValueError("confidence_threshold must be between 0.0 and 1.0.")

        predict_conf = (
            min(threshold, self.detector.uncertain_min_confidence)
            if self.detector.uncertain_min_confidence is not None
            else threshold
        )

        model = self.detector.load_model()
        class_ids = self.detector._resolve_class_ids(model)

        # Single-pass model.predict() + BYTETracker.update() guarantees exact detection parity
        # with non-tracking mode while attaching track IDs whenever ByteTrack associates them.
        if hasattr(model, "predict"):
            predict_kwargs: dict[str, Any] = {
                "source": str(image_file),
                "conf": predict_conf,
                "iou": self.detector.iou_threshold,
                "agnostic_nms": self.detector.agnostic_nms,
                "imgsz": self.detector.imgsz,
                "device": self.detector.device,
                "verbose": False,
            }
            if class_ids is not None:
                predict_kwargs["classes"] = class_ids
            results = model.predict(**predict_kwargs)
            if not results:
                return []

            result = results[0]
            names = getattr(result, "names", {}) or {}
            boxes = getattr(result, "boxes", None)
            if boxes is None or len(boxes) == 0:
                if self._byte_tracker is not None and hasattr(self._byte_tracker, "frame_id"):
                    self._byte_tracker.frame_id += 1
                return []

            track_id_by_idx: dict[int, int] = {}
            if hasattr(boxes, "cpu") and hasattr(boxes, "xywh"):
                bt = self._get_or_create_tracker()
                boxes_np = boxes.cpu().numpy()
                orig_img = getattr(result, "orig_img", None)
                tracks = bt.update(boxes_np, orig_img)
                if tracks is not None and len(tracks) > 0:
                    for row in tracks:
                        # Row format: [x1, y1, x2, y2, track_id, score, cls, idx]
                        det_idx = int(row[-1])
                        tid = int(row[4])
                        track_id_by_idx[det_idx] = tid

            raw_detections: list[DetectionResult] = []
            for idx, box in enumerate(boxes):
                conf = float(box.conf[0].item()) if hasattr(box.conf[0], "item") else float(box.conf[0])
                cls_id = int(box.cls[0].item()) if hasattr(box.cls[0], "item") else int(box.cls[0])
                label = str(names.get(cls_id, f"class_{cls_id}"))
                xyxy_raw = box.xyxy[0].tolist()
                x1, y1, x2, y2 = (
                    round(float(xyxy_raw[0]), 2),
                    round(float(xyxy_raw[1]), 2),
                    round(float(xyxy_raw[2]), 2),
                    round(float(xyxy_raw[3]), 2),
                )
                track_id = track_id_by_idx.get(idx)
                if track_id is None:
                    box_id_attr = getattr(box, "id", None)
                    if box_id_attr is not None and len(box_id_attr) > 0:
                        raw_id = box_id_attr[0]
                        track_id = int(raw_id.item()) if hasattr(raw_id, "item") else int(raw_id)

                raw_detections.append(
                    DetectionResult(
                        label=label,
                        confidence=round(min(1.0, max(0.0, conf)), 4),
                        bbox_xyxy=(x1, y1, x2, y2),
                        class_id=cls_id,
                        model_name=self.detector.model_name,
                        track_id=track_id,
                    )
                )
        else:
            # Fallback for mocked models that only expose model.track()
            track_kwargs: dict[str, Any] = {
                "source": str(image_file),
                "conf": predict_conf,
                "iou": self.detector.iou_threshold,
                "agnostic_nms": self.detector.agnostic_nms,
                "imgsz": self.detector.imgsz,
                "device": self.detector.device,
                "tracker": self.tracker_config,
                "persist": True,
                "verbose": False,
            }
            if class_ids is not None:
                track_kwargs["classes"] = class_ids

            results = model.track(**track_kwargs)
            if not results:
                return []

            result = results[0]
            names = getattr(result, "names", {}) or {}
            boxes = getattr(result, "boxes", None)
            if boxes is None or len(boxes) == 0:
                return []

            raw_detections = []
            for box in boxes:
                conf = float(box.conf[0].item()) if hasattr(box.conf[0], "item") else float(box.conf[0])
                cls_id = int(box.cls[0].item()) if hasattr(box.cls[0], "item") else int(box.cls[0])
                label = str(names.get(cls_id, f"class_{cls_id}"))
                xyxy_raw = box.xyxy[0].tolist()
                x1, y1, x2, y2 = (
                    round(float(xyxy_raw[0]), 2),
                    round(float(xyxy_raw[1]), 2),
                    round(float(xyxy_raw[2]), 2),
                    round(float(xyxy_raw[3]), 2),
                )
                box_id_attr = getattr(box, "id", None)
                track_id = None
                if box_id_attr is not None and len(box_id_attr) > 0:
                    raw_id = box_id_attr[0]
                    track_id = int(raw_id.item()) if hasattr(raw_id, "item") else int(raw_id)

                raw_detections.append(
                    DetectionResult(
                        label=label,
                        confidence=round(min(1.0, max(0.0, conf)), 4),
                        bbox_xyxy=(x1, y1, x2, y2),
                        class_id=cls_id,
                        model_name=self.detector.model_name,
                        track_id=track_id,
                    )
                )

        return filter_and_deduplicate_detections(
            raw_detections,
            allowed_classes=self.detector.allowed_classes,
            confidence_threshold=threshold,
            uncertain_min_confidence=self.detector.uncertain_min_confidence,
            iou_threshold=self.detector.iou_threshold,
        )


def compute_session_tracking_analytics(
    session_id: str,
    tracked_pairs: Sequence[tuple[FrameRecord, ObjectDetection]],
) -> SessionTrackingAnalytics:
    """Compute unique tracks, first/last seen timestamps, and frame history for a session."""
    grouped: dict[int, list[tuple[FrameRecord, ObjectDetection]]] = defaultdict(list)
    for frame, det in tracked_pairs:
        if det.track_id is None:
            continue
        if det.attributes.get("uncertain", False):
            continue
        grouped[det.track_id].append((frame, det))

    summaries: list[TrackSummary] = []
    total_tracked = 0
    for tid, pairs in sorted(grouped.items()):
        pairs.sort(key=lambda pair: (pair[0].frame_number, pair[0].timestamp))
        frame_nums = tuple(dict.fromkeys(p[0].frame_number for p in pairs))
        label_counts: dict[str, int] = defaultdict(int)
        for _, d in pairs:
            label_counts[d.object_label] += 1
        primary_label = max(label_counts.items(), key=lambda kv: kv[1])[0]
        total_tracked += len(pairs)
        confs = [float(p[1].confidence) for p in pairs]
        summaries.append(
            TrackSummary(
                track_id=tid,
                object_label=primary_label,
                frame_count=len(frame_nums),
                first_seen=pairs[0][0].timestamp,
                last_seen=pairs[-1][0].timestamp,
                first_frame_number=frame_nums[0],
                last_frame_number=frame_nums[-1],
                frame_numbers=frame_nums,
                max_confidence=round(max(confs), 4),
                session_id=session_id,
                min_confidence=round(min(confs), 4),
                avg_confidence=round(sum(confs) / len(confs), 4),
                bboxes=tuple(p[1].bbox for p in pairs),
                frame_ids=tuple(p[0].frame_id for p in pairs),
                annotated_image_paths=tuple(p[0].annotated_image_path or p[0].image_path for p in pairs),
            )
        )

    summaries.sort(key=lambda s: (s.first_frame_number, s.track_id))
    return SessionTrackingAnalytics(
        session_id=session_id,
        unique_track_count=len(summaries),
        total_tracked_detections=total_tracked,
        tracks=tuple(summaries),
    )
