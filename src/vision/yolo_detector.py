"""Ultralytics YOLO object detector implementation with class filtering and NMS."""

from pathlib import Path
from typing import Any, Sequence

from src.vision.detector import (
    DetectionResult,
    filter_and_deduplicate_detections,
)


class ModelLoadError(RuntimeError):
    """Raised when YOLO model weights cannot be loaded or downloaded."""


def _select_inference_device(requested_device: str | None = None) -> str:
    """Use CUDA GPU automatically when available, otherwise fall back to CPU."""
    if requested_device:
        return requested_device
    try:
        import torch

        return "cuda:0" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def find_unsupported_classes(model: Any, classes: Sequence[str]) -> tuple[str, ...]:
    """Return any requested class names not present in `model.names`."""
    if not classes:
        return ()
    names = getattr(model, "names", None)
    if not isinstance(names, dict) or not names:
        return tuple(c.strip() for c in classes if c.strip())
    supported = {str(cname).strip().lower() for cname in names.values()}
    return tuple(c.strip() for c in classes if c.strip() and c.strip().lower() not in supported)


class YOLODetector:
    """Configurable Ultralytics YOLO detector (supports COCO or custom aerial models)."""

    def __init__(
        self,
        model_path: str = "yolov8s.pt",
        confidence_threshold: float = 0.50,
        iou_threshold: float = 0.50,
        agnostic_nms: bool = True,
        imgsz: int = 800,
        allowed_classes: Sequence[str] | None = None,
        uncertain_min_confidence: float | None = None,
        device: str | None = None,
    ) -> None:
        if not 0.0 <= confidence_threshold <= 1.0:
            raise ValueError("confidence_threshold must be between 0.0 and 1.0.")
        if not 0.0 < iou_threshold <= 1.0:
            raise ValueError("iou_threshold must be in (0.0, 1.0].")
        if uncertain_min_confidence is not None and not 0.0 <= uncertain_min_confidence <= 1.0:
            raise ValueError("uncertain_min_confidence must be between 0.0 and 1.0.")

        self.model_path = model_path.strip() or "yolov8s.pt"
        self.confidence_threshold = float(confidence_threshold)
        self.iou_threshold = float(iou_threshold)
        self.agnostic_nms = bool(agnostic_nms)
        self.imgsz = max(320, int(imgsz))
        self.allowed_classes: tuple[str, ...] | None = (
            tuple(c.strip() for c in allowed_classes if c.strip())
            if allowed_classes is not None
            else None
        )
        self.uncertain_min_confidence = uncertain_min_confidence
        self.device = _select_inference_device(device)
        self._model: Any = None

    @property
    def model_name(self) -> str:
        return Path(self.model_path).name

    def load_model(self) -> Any:
        """Load and cache the YOLO model once for reuse across frames."""
        if self._model is not None:
            return self._model

        try:
            from ultralytics import YOLO
        except ImportError as exc:
            raise ModelLoadError(
                "ultralytics is not installed. Run `pip install ultralytics`."
            ) from exc

        try:
            self._model = YOLO(self.model_path)
            return self._model
        except Exception as exc:
            raise ModelLoadError(
                f"Failed to load YOLO model '{self.model_path}'. "
                "If this is the first run, verify internet access to download weights "
                f"or provide a valid local .pt file. Underlying error: {exc}"
            ) from exc

    def get_unsupported_classes(
        self, classes: Sequence[str] | None = None
    ) -> tuple[str, ...]:
        """Return configured classes not supported by the loaded model's class map."""
        target = classes if classes is not None else self.allowed_classes
        if not target:
            return ()
        model = self.load_model()
        return find_unsupported_classes(model, target)

    def _resolve_class_ids(self, model: Any) -> list[int] | None:
        """Map configured `allowed_classes` to integer class IDs on the loaded model."""
        if self.allowed_classes is None:
            return None
        names = getattr(model, "names", None)
        if not isinstance(names, dict) or not names:
            return None
        wanted = {c.lower() for c in self.allowed_classes}
        matched_ids = [
            int(cid) for cid, cname in names.items() if str(cname).lower() in wanted
        ]
        return matched_ids if matched_ids else None

    def detect(
        self, frame_path: str, confidence_threshold: float | None = None
    ) -> list[DetectionResult]:
        """Run YOLO inference on a single image file with NMS and class filtering."""
        image_file = Path(frame_path)
        if not image_file.is_file():
            raise FileNotFoundError(f"Frame image not found: {frame_path}")

        threshold = (
            self.confidence_threshold
            if confidence_threshold is None
            else float(confidence_threshold)
        )
        if not 0.0 <= threshold <= 1.0:
            raise ValueError("confidence_threshold must be between 0.0 and 1.0.")

        predict_conf = (
            min(threshold, self.uncertain_min_confidence)
            if self.uncertain_min_confidence is not None
            else threshold
        )

        model = self.load_model()
        predict_kwargs: dict[str, Any] = {
            "source": str(image_file),
            "conf": predict_conf,
            "iou": self.iou_threshold,
            "agnostic_nms": self.agnostic_nms,
            "imgsz": self.imgsz,
            "device": self.device,
            "verbose": False,
        }
        class_ids = self._resolve_class_ids(model)
        if class_ids is not None:
            predict_kwargs["classes"] = class_ids

        results = model.predict(**predict_kwargs)
        if not results:
            return []

        result = results[0]
        names = getattr(result, "names", {}) or {}
        boxes = getattr(result, "boxes", None)
        if boxes is None or len(boxes) == 0:
            return []

        raw_detections: list[DetectionResult] = []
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
            raw_detections.append(
                DetectionResult(
                    label=label,
                    confidence=round(min(1.0, max(0.0, conf)), 4),
                    bbox_xyxy=(x1, y1, x2, y2),
                    class_id=cls_id,
                    model_name=self.model_name,
                )
            )

        return filter_and_deduplicate_detections(
            raw_detections,
            allowed_classes=self.allowed_classes,
            confidence_threshold=threshold,
            uncertain_min_confidence=self.uncertain_min_confidence,
            iou_threshold=self.iou_threshold,
        )
