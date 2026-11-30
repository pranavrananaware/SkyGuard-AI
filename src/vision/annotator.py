"""Image annotation helper for drawing bounding boxes and labels on separate copies."""

from pathlib import Path
from typing import Sequence

import cv2

from src.vision.detector import DetectionResult

# Distinct BGR colors for common security classes, plus deterministic fallback palette
_CLASS_COLORS_BGR: dict[str, tuple[int, int, int]] = {
    "person": (60, 220, 60),
    "car": (255, 165, 0),
    "truck": (0, 140, 255),
    "bus": (255, 80, 180),
    "motorcycle": (0, 220, 220),
    "bicycle": (220, 220, 0),
    "dog": (180, 105, 255),
}

_FALLBACK_PALETTE: tuple[tuple[int, int, int], ...] = (
    (255, 120, 60),
    (80, 200, 255),
    (200, 90, 255),
    (90, 255, 160),
    (255, 210, 80),
)


def _color_for_label(label: str) -> tuple[int, int, int]:
    key = label.lower()
    if key in _CLASS_COLORS_BGR:
        return _CLASS_COLORS_BGR[key]
    idx = sum(ord(ch) for ch in key) % len(_FALLBACK_PALETTE)
    return _FALLBACK_PALETTE[idx]


def _boxes_overlap(
    box_a: tuple[int, int, int, int], box_b: tuple[int, int, int, int]
) -> bool:
    return not (
        box_a[2] <= box_b[0]
        or box_a[0] >= box_b[2]
        or box_a[3] <= box_b[1]
        or box_a[1] >= box_b[3]
    )


def annotate_frame_image(
    source_path: Path,
    output_path: Path,
    detections: Sequence[DetectionResult],
) -> Path:
    """Draw bounding boxes, class labels, and confidence percentages onto a copy."""
    if not source_path.is_file():
        raise FileNotFoundError(f"Source frame image not found: {source_path}")

    image = cv2.imread(str(source_path))
    if image is None:
        raise ValueError(f"OpenCV could not read image file: {source_path}")

    img_h, img_w = image.shape[:2]
    placed_label_boxes: list[tuple[int, int, int, int]] = []

    for det in detections:
        if det.bbox_xyxy is None:
            continue
        x1, y1, x2, y2 = (int(round(v)) for v in det.bbox_xyxy)
        color = _color_for_label(det.label)
        cv2.rectangle(image, (x1, y1), (x2, y2), color, thickness=2)

        display_label = det.label.replace("_", " ").title()
        caption = (
            f"{display_label} #{det.track_id} | {det.confidence * 100:.0f}%"
            if det.track_id is not None
            else f"{display_label} | {det.confidence * 100:.0f}%"
        )
        (text_w, text_h), baseline = cv2.getTextSize(
            caption, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2
        )
        box_w = text_w + 8
        box_h = text_h + baseline + 6
        label_left = max(0, min(x1, max(0, img_w - box_w)))
        label_top = max(0, y1 - box_h)

        # Nudge label vertically if it overlaps an already-placed label
        for _ in range(6):
            candidate = (label_left, label_top, label_left + box_w, label_top + box_h)
            if not any(_boxes_overlap(candidate, prev) for prev in placed_label_boxes):
                break
            next_top = label_top + box_h + 2
            if next_top + box_h <= img_h:
                label_top = next_top
            elif label_top - box_h - 2 >= 0:
                label_top = label_top - box_h - 2
            else:
                break

        final_box = (label_left, label_top, label_left + box_w, label_top + box_h)
        placed_label_boxes.append(final_box)

        cv2.rectangle(
            image,
            (final_box[0], final_box[1]),
            (final_box[2], final_box[3]),
            color,
            thickness=-1,
        )
        cv2.putText(
            image,
            caption,
            (final_box[0] + 4, final_box[1] + text_h + 2),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (15, 15, 15),
            thickness=2,
            lineType=cv2.LINE_AA,
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    ok = cv2.imwrite(str(output_path), image)
    if not ok:
        raise OSError(f"Failed to write annotated image to {output_path}")
    return output_path
