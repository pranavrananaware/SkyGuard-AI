"""Configurable Vision-Language Model (VLM) providers and frame description service."""

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time
from typing import Any, Callable, Protocol, Sequence

import cv2
import numpy as np
import requests

from src.config import AppConfig
from src.database.models import FrameDescriptionRecord, ObjectDetection
from src.database.repository import SQLiteRepository

SCENE_CATEGORIES: tuple[str, ...] = (
    "Road / Roadway",
    "Industrial Area",
    "Warehouse",
    "Factory",
    "Parking Area",
    "Building Entrance",
    "Gate / Checkpoint",
    "Loading / Unloading Area",
    "Construction Site",
    "Residential Area",
    "Commercial Area",
    "Open Ground",
    "Agricultural Area",
    "Other",
    "Unknown",
)

DEFAULT_VLM_PROMPT = (
    "Analyze this drone surveillance frame and return ONLY valid JSON with these keys:\n"
    '{\n'
    '  "scene_category": "<best match from: Road / Roadway, Industrial Area, Warehouse, Factory, '
    'Parking Area, Building Entrance, Gate / Checkpoint, Loading / Unloading Area, Construction Site, '
    'Residential Area, Commercial Area, Open Ground, Agricultural Area, Other, Unknown, or a concise specific category>",\n'
    '  "description": "<1-2 concise sentences describing only clearly visible environment, structures, roads, gates, vehicles, or people>",\n'
    '  "confidence": <number 0.0 to 1.0>,\n'
    '  "features": {\n'
    '    "roads_pathways": "<none or brief visible detail>",\n'
    '    "buildings_structures": "<none or brief visible detail>",\n'
    '    "parking_areas": "<none or brief visible detail>",\n'
    '    "gates_barriers": "<none or brief visible detail>",\n'
    '    "industrial_equipment": "<none or brief visible detail>",\n'
    '    "loading_areas": "<none or brief visible detail>",\n'
    '    "construction_areas": "<none or brief visible detail>"\n'
    '  }\n'
    '}\n'
    "Strict rules: Classify ONLY what is visually supported by the frame. "
    "Never invent facility names, GPS locations, or unseen objects. "
    "If blurry or uncertain, use scene_category 'Unknown' and low confidence."
)


class VLMProviderError(RuntimeError):
    """Raised when a VLM provider returns an invalid or failed response."""


class VLMProvider(Protocol):
    """Interface for pluggable Vision-Language Model providers."""

    @property
    def provider_name(self) -> str:
        ...

    @property
    def model_name(self) -> str:
        ...

    def describe_frame(self, image_path: Path, prompt: str = DEFAULT_VLM_PROMPT) -> str:
        """Return a concise visual description for `image_path`."""
        ...


def _encode_image_b64(image_path: Path, max_dim: int = 1024) -> str:
    if not image_path.is_file():
        raise FileNotFoundError(f"Frame image not found: {image_path}")
    img = cv2.imread(str(image_path))
    if img is None:
        return base64.b64encode(image_path.read_bytes()).decode("ascii")
    h, w = img.shape[:2]
    scale = max_dim / max(h, w)
    if scale < 1.0:
        img = cv2.resize(img, (int(w * scale), int(h * scale)))
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    if not ok:
        return base64.b64encode(image_path.read_bytes()).decode("ascii")
    return base64.b64encode(buf.tobytes()).decode("ascii")


class OpenAIVLMProvider:
    """OpenAI Vision Chat Completions provider."""

    def __init__(self, api_key: str, model: str = "gpt-4o-mini", timeout_sec: int = 30) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_sec

    @property
    def provider_name(self) -> str:
        return "openai"

    @property
    def model_name(self) -> str:
        return self._model

    def describe_frame(self, image_path: Path, prompt: str = DEFAULT_VLM_PROMPT) -> str:
        b64 = _encode_image_b64(image_path)
        resp = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self._model,
                "temperature": 0.1,
                "max_tokens": 250,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
                            },
                        ],
                    }
                ],
            },
            timeout=self._timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        text = str(data["choices"][0]["message"]["content"]).strip()
        if not text:
            raise VLMProviderError("OpenAI VLM returned an empty description.")
        return text


class GeminiVLMProvider:
    """Google Gemini multimodal REST provider."""

    def __init__(
        self, api_key: str, model: str = "gemini-3.8-flash", timeout_sec: int = 30
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_sec

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model

    def describe_frame(self, image_path: Path, prompt: str = DEFAULT_VLM_PROMPT) -> str:
        b64 = _encode_image_b64(image_path)
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._model}:generateContent"
        )
        try:
            resp = requests.post(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": self._api_key,
                },
                json={
                    "contents": [
                        {
                            "role": "user",
                            "parts": [
                                {"text": prompt},
                                {"inline_data": {"mime_type": "image/jpeg", "data": b64}},
                            ],
                        }
                    ],
                    "generationConfig": {"temperature": 0.1, "maxOutputTokens": 250},
                },
                timeout=self._timeout,
            )
        except requests.Timeout as exc:
            raise VLMProviderError(
                f"Gemini API request timed out after {self._timeout}s."
            ) from exc
        except requests.RequestException as exc:
            raise VLMProviderError(
                f"Network error connecting to Gemini API: {exc.__class__.__name__}"
            ) from exc

        if resp.status_code in (401, 403):
            raise VLMProviderError(
                "Gemini API authentication failed (invalid or unauthorized GOOGLE_API_KEY)."
            )
        if resp.status_code == 400:
            raise VLMProviderError(
                "Gemini API rejected the request (HTTP 400). Verify your GOOGLE_API_KEY and image format."
            )
        if resp.status_code == 404:
            raise VLMProviderError(
                f"Gemini model '{self._model}' was not found or is unsupported (HTTP 404)."
            )
        if resp.status_code == 429:
            raise VLMProviderError(
                "Gemini API quota or rate limit exceeded (HTTP 429). Wait and retry or reduce frame count."
            )
        if not resp.ok:
            raise VLMProviderError(
                f"Gemini API error (HTTP {resp.status_code})."
            )

        try:
            data = resp.json()
            text = str(data["candidates"][0]["content"]["parts"][0]["text"]).strip()
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise VLMProviderError(
                "Gemini VLM returned an unexpected or empty response structure."
            ) from exc

        if not text:
            raise VLMProviderError("Gemini VLM returned an empty description.")
        return text


class OllamaVLMProvider:
    """Local Ollama multimodal VLM provider (e.g., llava, qwen2.5vl)."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "llava",
        timeout_sec: int = 45,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout_sec

    @property
    def provider_name(self) -> str:
        return "ollama"

    @property
    def model_name(self) -> str:
        return self._model

    def describe_frame(self, image_path: Path, prompt: str = DEFAULT_VLM_PROMPT) -> str:
        b64 = _encode_image_b64(image_path)
        resp = requests.post(
            f"{self._base_url}/api/generate",
            json={
                "model": self._model,
                "prompt": prompt,
                "images": [b64],
                "stream": False,
            },
            timeout=self._timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        text = str(data.get("response", "")).strip()
        if not text:
            raise VLMProviderError("Ollama VLM returned an empty description.")
        return text


def _is_usable_key(value: str) -> bool:
    cleaned = value.strip()
    return bool(cleaned) and not cleaned.lower().startswith("your_")


def build_configured_vlm_provider(config: AppConfig) -> VLMProvider | None:
    """Build a VLM provider from `AppConfig`, or None when offline/unconfigured."""
    provider = config.vlm_provider.lower()
    if provider == "offline":
        return None
    if provider in ("openai", "auto") and _is_usable_key(config.openai_api_key):
        return OpenAIVLMProvider(api_key=config.openai_api_key, model=config.vlm_model)
    if provider in ("gemini", "auto") and _is_usable_key(config.google_api_key):
        model = config.vlm_model if "gemini" in config.vlm_model.lower() else "gemini-3.8-flash"
        return GeminiVLMProvider(api_key=config.google_api_key, model=model)
    if provider == "ollama":
        model = config.vlm_model if config.vlm_model != "gpt-4o-mini" else "llava"
        return OllamaVLMProvider(base_url=config.ollama_base_url, model=model)
    return None


def _parse_vlm_scene_response(raw_text: str) -> tuple[str, str, float, dict[str, Any]]:
    """Parse structured JSON scene classification, falling back cleanly for plain-text responses."""
    cleaned = raw_text.strip()
    fenced = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE | re.DOTALL).strip()
    try:
        payload = json.loads(fenced)
        if isinstance(payload, dict):
            cat = str(payload.get("scene_category") or "Unknown").strip() or "Unknown"
            desc = str(payload.get("description") or "").strip() or cleaned
            try:
                conf = float(payload.get("confidence", 0.0))
            except (TypeError, ValueError):
                conf = 0.0
            conf = round(min(1.0, max(0.0, conf)), 4)
            feats = payload.get("features")
            features_dict = feats if isinstance(feats, dict) else {}
            return cat, desc, conf, features_dict
    except (json.JSONDecodeError, TypeError, ValueError):
        pass
    return "Unknown", cleaned, 0.0, {}


def _compute_frame_signature(image_path: Path) -> np.ndarray | None:
    """Compute a small grayscale thumbnail for near-duplicate frame detection."""
    if not image_path.is_file():
        return None
    img = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return None
    return cv2.resize(img, (64, 36), interpolation=cv2.INTER_AREA)


def _frames_nearly_identical(
    sig_a: np.ndarray | None,
    sig_b: np.ndarray | None,
    mad_threshold: float = 4.0,
) -> bool:
    if sig_a is None or sig_b is None:
        return False
    diff = np.abs(sig_a.astype(np.float32) - sig_b.astype(np.float32))
    return float(np.mean(diff)) < mad_threshold


def detect_yolo_vlm_disagreement(
    detections: Sequence[ObjectDetection], description: str
) -> tuple[bool, str | None]:
    """Compare confident YOLO detections against VLM description for obvious conflicts."""
    confident_labels = sorted(
        {
            d.object_label.lower()
            for d in detections
            if not d.attributes.get("uncertain", False)
        }
    )
    if not confident_labels or not description.strip():
        return False, None

    desc_lower = description.lower()
    conflicts: list[str] = []

    # Check common industrial false-positive conflicts (e.g., bus/train vs container/building)
    if "bus" in confident_labels and (
        "container" in desc_lower or "shipping" in desc_lower or "no bus" in desc_lower
    ):
        conflicts.append("YOLO detected 'bus', whereas VLM describes a shipping container or non-bus object.")
    if "train" in confident_labels and (
        "warehouse" in desc_lower or "building" in desc_lower or "structure" in desc_lower or "no train" in desc_lower
    ):
        conflicts.append("YOLO detected 'train', whereas VLM describes a warehouse/structure.")
    if "person" in confident_labels and (
        "no people" in desc_lower or "no person" in desc_lower or "empty" in desc_lower
    ):
        conflicts.append("YOLO detected 'person', whereas VLM indicates no people are visible.")

    # Also check if YOLO flagged a class not mentioned at all when VLM explicitly denies vehicles
    vehicle_labels = {"car", "truck", "bus", "motorcycle"}
    if any(lbl in vehicle_labels for lbl in confident_labels) and "no vehicle" in desc_lower:
        conflicts.append("YOLO detected vehicle(s), whereas VLM states no vehicles are visible.")

    if conflicts:
        return True, " ".join(conflicts)
    return False, None


@dataclass(frozen=True)
class VLMDescriptionBatchSummary:
    """Summary metrics from running VLM descriptions over sampled session frames."""

    session_id: str
    provider: str
    model_name: str
    frames_evaluated: int
    succeeded_count: int
    cached_skipped_count: int
    failed_count: int
    disagreement_count: int
    duration_sec: float
    errors: tuple[str, ...] = ()


class FrameDescriptionService:
    """Generates, caches, and cross-checks VLM descriptions for extracted frames."""

    def __init__(
        self,
        repository: SQLiteRepository,
        provider: VLMProvider | None,
    ) -> None:
        self.repository = repository
        self.provider = provider

    def describe_frame(
        self,
        frame_id: str,
        force_rerun: bool = False,
        prompt: str = DEFAULT_VLM_PROMPT,
    ) -> FrameDescriptionRecord:
        """Generate or return cached VLM description for a single frame."""
        self.repository.initialize()
        if not force_rerun:
            existing = self.repository.get_frame_description(frame_id)
            if existing is not None and existing.processing_status == "completed":
                return existing

        frame = self.repository.get_frame_by_id(frame_id)
        if frame is None:
            raise ValueError(f"Frame not found: {frame_id}")

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if self.provider is None:
            record = FrameDescriptionRecord(
                frame_id=frame_id,
                description="",
                model_name="none",
                provider="offline",
                processing_status="failed",
                error_details="No VLM provider configured (missing API key or local provider).",
                processed_at=now_iso,
            )
            return self.repository.upsert_frame_description(record)

        try:
            if not frame.image_path:
                raise FileNotFoundError(f"Frame {frame_id} has no image_path on disk.")
            raw_text = self.provider.describe_frame(Path(frame.image_path), prompt=prompt)
            if not raw_text or not raw_text.strip():
                raise VLMProviderError("VLM returned an empty description.")

            scene_cat, desc_text, scene_conf, scene_feats = _parse_vlm_scene_response(raw_text)
            detections = self.repository.get_detections_by_frame(frame_id)
            disagree, note = detect_yolo_vlm_disagreement(detections, desc_text)

            record = FrameDescriptionRecord(
                frame_id=frame_id,
                description=desc_text,
                model_name=self.provider.model_name,
                provider=self.provider.provider_name,
                processing_status="completed",
                error_details=None,
                yolo_vlm_disagreement=disagree,
                disagreement_note=note,
                scene_category=scene_cat,
                scene_confidence=scene_conf,
                scene_features=scene_feats,
                processed_at=now_iso,
            )
        except Exception as exc:
            record = FrameDescriptionRecord(
                frame_id=frame_id,
                description="",
                model_name=self.provider.model_name,
                provider=self.provider.provider_name,
                processing_status="failed",
                error_details=str(exc),
                processed_at=now_iso,
            )

        return self.repository.upsert_frame_description(record)

    def describe_session(
        self,
        session_id: str,
        sample_every_n: int = 3,
        max_frames: int = 10,
        force_rerun: bool = False,
        progress_callback: Callable[[int, int], None] | None = None,
        deduplicate_similar_frames: bool = False,
    ) -> VLMDescriptionBatchSummary:
        """Generate VLM descriptions for sampled frames in a session."""
        start_perf = time.perf_counter()
        self.repository.initialize()

        all_frames = self.repository.get_frames_by_session(session_id, limit=500)
        step = max(1, int(sample_every_n))
        sampled = all_frames[::step][: max(1, int(max_frames))]

        succeeded = 0
        cached_skipped = 0
        failed = 0
        disagreements = 0
        errors: list[str] = []

        last_sig: np.ndarray | None = None
        last_rec: FrameDescriptionRecord | None = None

        for idx, frame in enumerate(sampled, start=1):
            if not force_rerun:
                existing = self.repository.get_frame_description(frame.frame_id)
                if existing is not None and existing.processing_status == "completed":
                    cached_skipped += 1
                    if existing.yolo_vlm_disagreement:
                        disagreements += 1
                    if frame.image_path:
                        last_sig = _compute_frame_signature(Path(frame.image_path))
                        last_rec = existing
                    if progress_callback is not None:
                        progress_callback(idx, len(sampled))
                    continue

            cur_sig = _compute_frame_signature(Path(frame.image_path)) if frame.image_path else None
            if (
                deduplicate_similar_frames
                and not force_rerun
                and last_rec is not None
                and last_rec.processing_status == "completed"
                and _frames_nearly_identical(cur_sig, last_sig)
            ):
                now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                detections = self.repository.get_detections_by_frame(frame.frame_id)
                disagree, note = detect_yolo_vlm_disagreement(detections, last_rec.description)
                cached_rec = FrameDescriptionRecord(
                    frame_id=frame.frame_id,
                    description=last_rec.description,
                    model_name=last_rec.model_name,
                    provider=last_rec.provider,
                    processing_status="completed",
                    error_details=None,
                    yolo_vlm_disagreement=disagree,
                    disagreement_note=note,
                    scene_category=last_rec.scene_category,
                    scene_confidence=last_rec.scene_confidence,
                    scene_features=dict(last_rec.scene_features),
                    processed_at=now_iso,
                )
                self.repository.upsert_frame_description(cached_rec)
                cached_skipped += 1
                if disagree:
                    disagreements += 1
                if progress_callback is not None:
                    progress_callback(idx, len(sampled))
                continue

            rec = self.describe_frame(frame.frame_id, force_rerun=force_rerun)
            if rec.processing_status == "completed":
                succeeded += 1
                last_sig = cur_sig
                last_rec = rec
                if rec.yolo_vlm_disagreement:
                    disagreements += 1
            else:
                failed += 1
                if rec.error_details:
                    errors.append(f"{frame.frame_id}: {rec.error_details}")

            if progress_callback is not None:
                progress_callback(idx, len(sampled))

        elapsed = round(time.perf_counter() - start_perf, 3)
        return VLMDescriptionBatchSummary(
            session_id=session_id,
            provider=self.provider.provider_name if self.provider else "offline",
            model_name=self.provider.model_name if self.provider else "none",
            frames_evaluated=len(sampled),
            succeeded_count=succeeded,
            cached_skipped_count=cached_skipped,
            failed_count=failed,
            disagreement_count=disagreements,
            duration_sec=elapsed,
            errors=tuple(errors),
        )
