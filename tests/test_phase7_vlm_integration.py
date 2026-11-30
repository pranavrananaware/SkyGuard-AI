"""Phase 7 pytest suite for VLM frame descriptions, caching, disagreement, and agent integration."""

from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
import requests

from src.agent.analyst import GroundedSecurityAnalystAgent
from src.config import AppConfig
from src.database.models import FrameRecord, MonitoringSession, ObjectDetection
from src.database.repository import SQLiteRepository
from src.vision.vlm import (
    FrameDescriptionService,
    GeminiVLMProvider,
    VLMProviderError,
    build_configured_vlm_provider,
    detect_yolo_vlm_disagreement,
)


def _write_img(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = np.zeros((120, 160, 3), dtype=np.uint8)
    assert cv2.imwrite(str(path), img)
    return path


def _seed_vlm_session(tmp_path: Path) -> tuple[SQLiteRepository, list[str]]:
    repo = SQLiteRepository(tmp_path / "phase7.db")
    repo.initialize()
    repo.create_session(
        MonitoringSession(
            session_id="sess-vlm",
            drone_id="DRONE-01",
            name="VLM Test Patrol",
            source_type="video_file",
            status="completed",
            started_at="2026-11-29T10:00:00Z",
            is_simulated=True,
            created_at="2026-11-29T10:00:00Z",
        )
    )
    fids: list[str] = []
    for idx in (1, 2, 3):
        fid = f"vlm-f{idx}"
        img = _write_img(tmp_path / "frames" / f"{fid}.jpg")
        repo.insert_frame_with_detections(
            FrameRecord(
                frame_id=fid,
                session_id="sess-vlm",
                frame_number=idx,
                timestamp=f"2026-11-29T10:00:0{idx}Z",
                image_path=str(img),
                drone_id="DRONE-01",
                latitude=37.7752,
                longitude=-122.4188,
                altitude=35.0,
                zone="Warehouse",
                processing_status="completed",
                created_at="2026-11-29T10:00:00Z",
            ),
            [
                ObjectDetection(
                    detection_id=f"{fid}-d1",
                    frame_id=fid,
                    object_label="bus" if idx == 1 else "truck",
                    confidence=0.72,
                    bbox=(10.0, 10.0, 90.0, 80.0),
                    attributes={"uncertain": False},
                    model_name="yolov8s.pt",
                    created_at="2026-11-29T10:00:00Z",
                )
            ],
        )
        fids.append(fid)
    return repo, fids


def test_missing_api_key_and_offline_operation(tmp_path: Path) -> None:
    """When no VLM key/provider is configured, build returns None and service fails cleanly."""
    cfg = AppConfig(vlm_provider="auto", openai_api_key="", google_api_key="")
    assert build_configured_vlm_provider(cfg) is None

    repo, fids = _seed_vlm_session(tmp_path)
    svc = FrameDescriptionService(repo, provider=None)
    rec = svc.describe_frame(fids[0])
    assert rec.processing_status == "failed"
    assert rec.description == ""
    assert "No VLM provider configured" in (rec.error_details or "")
    # Existing YOLO detections must remain untouched
    assert len(repo.get_detections_by_frame(fids[0])) == 1


def test_vlm_persistence_caching_and_yolo_preservation(tmp_path: Path) -> None:
    """VLM descriptions persist, cache on re-run, and never alter YOLO detections."""
    repo, fids = _seed_vlm_session(tmp_path)
    calls = 0

    class _MockVLM:
        provider_name = "mock-vlm"
        model_name = "mock-vision-1"

        def describe_frame(self, image_path: Path, prompt: str = "") -> str:
            nonlocal calls
            calls += 1
            return "A cargo truck is parked beside a metal warehouse loading bay."

    svc = FrameDescriptionService(repo, provider=_MockVLM())
    summary1 = svc.describe_session("sess-vlm", sample_every_n=2, max_frames=5)
    assert summary1.frames_evaluated == 2  # f1 and f3
    assert summary1.succeeded_count == 2
    assert calls == 2

    # Second run without force_rerun must use cache
    summary2 = svc.describe_session("sess-vlm", sample_every_n=2, max_frames=5)
    assert summary2.cached_skipped_count == 2
    assert summary2.succeeded_count == 0
    assert calls == 2

    # YOLO detections preserved unchanged
    dets = repo.get_detections_by_frame(fids[0])
    assert dets[0].object_label == "bus"
    assert dets[0].confidence == 0.72


def test_yolo_vlm_disagreement_detection(tmp_path: Path) -> None:
    """Disagreements between YOLO labels and VLM descriptions are flagged for review."""
    repo, fids = _seed_vlm_session(tmp_path)

    class _ConflictVLM:
        provider_name = "mock-vlm"
        model_name = "mock-vision-1"

        def describe_frame(self, image_path: Path, prompt: str = "") -> str:
            return "Two rectangular shipping containers stacked near the warehouse yard."

    svc = FrameDescriptionService(repo, provider=_ConflictVLM())
    rec = svc.describe_frame(fids[0])
    assert rec.processing_status == "completed"
    assert rec.yolo_vlm_disagreement is True
    assert "shipping container" in (rec.disagreement_note or "").lower()
    # Original YOLO 'bus' label is NOT silently relabeled
    assert repo.get_detections_by_frame(fids[0])[0].object_label == "bus"

    # Also test direct helper
    disagree, note = detect_yolo_vlm_disagreement(
        repo.get_detections_by_frame(fids[1]),
        "A white truck driving on the service road.",
    )
    assert disagree is False
    assert note is None


def test_invalid_response_failure_and_retry(tmp_path: Path) -> None:
    """Empty or failing VLM responses record failed status and can be retried."""
    repo, fids = _seed_vlm_session(tmp_path)

    class _FlakyVLM:
        provider_name = "mock-vlm"
        model_name = "mock-vision-1"
        should_fail = True

        def describe_frame(self, image_path: Path, prompt: str = "") -> str:
            if self.should_fail:
                return "   "  # invalid empty response
            return "A white delivery truck near the warehouse entrance."

    vlm = _FlakyVLM()
    svc = FrameDescriptionService(repo, provider=vlm)

    failed_rec = svc.describe_frame(fids[1])
    assert failed_rec.processing_status == "failed"
    assert failed_rec.error_details is not None

    vlm.should_fail = False
    retried = svc.describe_frame(fids[1])
    assert retried.processing_status == "completed"
    assert "delivery truck" in retried.description


def test_ai_assistant_uses_vlm_descriptions_and_cites_conflicts(tmp_path: Path) -> None:
    """GroundedSecurityAnalystAgent incorporates VLM descriptions, citations, and conflicts."""
    repo, fids = _seed_vlm_session(tmp_path)

    class _WarehouseVLM:
        provider_name = "mock-vlm"
        model_name = "mock-vision-1"

        def describe_frame(self, image_path: Path, prompt: str = "") -> str:
            return "A large blue shipping container sits in the warehouse yard."

    FrameDescriptionService(repo, provider=_WarehouseVLM()).describe_frame(fids[0])

    cfg = AppConfig(sqlite_db_path=tmp_path / "phase7.db", llm_provider="offline")
    agent = GroundedSecurityAnalystAgent(repo, config=cfg, llm_client=None)
    resp = agent.ask("What is happening near the warehouse?")

    assert fids[0] in resp.referenced_frame_ids
    assert "shipping container" in resp.answer.lower()
    assert "conflict" in resp.answer.lower()
    assert "simulated telemetry" in resp.answer.lower()


def test_gemini_provider_error_handling_and_key_safety(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GeminiVLMProvider handles 401/404/429/timeout cleanly and never leaks API keys."""
    cfg_placeholder = AppConfig(
        vlm_provider="gemini",
        vlm_model="gemini-2.5-flash",
        google_api_key="your_google_api_key_here",
    )
    assert build_configured_vlm_provider(cfg_placeholder) is None

    img = _write_img(tmp_path / "gemini_test.jpg")
    secret_key = "SECRET_TEST_KEY_DO_NOT_LEAK"
    provider = GeminiVLMProvider(api_key=secret_key, model="gemini-2.5-flash")

    for status_code, expected_substr in [
        (401, "authentication failed"),
        (404, "not found or is unsupported"),
        (429, "quota or rate limit exceeded"),
    ]:
        monkeypatch.setattr(
            requests,
            "post",
            lambda *a, sc=status_code, **kw: SimpleNamespace(status_code=sc, ok=False),
        )
        with pytest.raises(VLMProviderError) as exc_info:
            provider.describe_frame(img)
        msg = str(exc_info.value)
        assert expected_substr in msg.lower()
        assert secret_key not in msg

    def _raise_timeout(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise requests.Timeout("timed out")

    monkeypatch.setattr(requests, "post", _raise_timeout)
    with pytest.raises(VLMProviderError) as exc_info:
        provider.describe_frame(img)
    assert "timed out" in str(exc_info.value).lower()
    assert secret_key not in str(exc_info.value)


def test_retriever_includes_vlm_frames_outside_25_window_without_duplicates(
    tmp_path: Path,
) -> None:
    """Retriever includes older VLM-described frames outside the 25-frame window cleanly."""
    from src.agent.retriever import EvidenceQuery, SQLiteEvidenceRetriever

    repo = SQLiteRepository(tmp_path / "window.db")
    repo.initialize()
    repo.create_session(
        MonitoringSession(
            session_id="sess-old",
            drone_id="DRONE-01",
            name="Older VLM Session",
            source_type="video_file",
            status="completed",
            started_at="2026-11-29T08:00:00Z",
            is_simulated=True,
            created_at="2026-11-29T08:00:00Z",
        )
    )
    old_img = _write_img(tmp_path / "frames" / "old.jpg")
    repo.insert_frame_with_detections(
        FrameRecord(
            frame_id="old-vlm-f1",
            session_id="sess-old",
            frame_number=1,
            timestamp="2026-11-29T08:01:00Z",
            image_path=str(old_img),
            drone_id="DRONE-01",
            latitude=37.7749,
            longitude=-122.4194,
            altitude=35.0,
            zone="Main Gate",
            processing_status="completed",
            created_at="2026-11-29T08:01:00Z",
        ),
        [
            ObjectDetection(
                detection_id="old-d1",
                frame_id="old-vlm-f1",
                object_label="truck",
                confidence=0.80,
                attributes={"uncertain": False},
                created_at="2026-11-29T08:01:00Z",
            )
        ],
    )

    class _OldVLM:
        provider_name = "mock-vlm"
        model_name = "mock-1"

        def describe_frame(self, image_path: Path, prompt: str = "") -> str:
            return "Older frame showing a blue truck at Main Gate."

    FrameDescriptionService(repo, _OldVLM()).describe_frame("old-vlm-f1")

    # Insert 27 newer frames without VLM descriptions so old-vlm-f1 falls outside top 25
    repo.create_session(
        MonitoringSession(
            session_id="sess-new",
            drone_id="DRONE-02",
            name="Newer Session",
            source_type="video_file",
            status="completed",
            started_at="2026-11-29T12:00:00Z",
            is_simulated=True,
            created_at="2026-11-29T12:00:00Z",
        )
    )
    for i in range(1, 28):
        fid = f"new-f{i:02d}"
        repo.insert_frame(
            FrameRecord(
                frame_id=fid,
                session_id="sess-new",
                frame_number=i,
                timestamp=f"2026-11-29T12:00:{i:02d}Z",
                drone_id="DRONE-02",
                latitude=37.7750,
                longitude=-122.4190,
                altitude=35.0,
                zone="Warehouse",
                processing_status="completed",
                created_at="2026-11-29T12:00:00Z",
            )
        )

    retriever = SQLiteEvidenceRetriever(repo)
    bundle = retriever.retrieve(EvidenceQuery(limit=25))
    fids = [f.frame_id for f in bundle.frames]
    assert "old-vlm-f1" in fids
    assert len(fids) == len(set(fids))  # no duplicate frames
    # Timestamp descending order preserved
    timestamps = [f.timestamp for f in bundle.frames]
    assert timestamps == sorted(timestamps, reverse=True)

    # Filter respect: querying Warehouse must NOT inject Main Gate VLM frame
    wh_bundle = retriever.retrieve(EvidenceQuery(zone="Warehouse", limit=25))
    assert "old-vlm-f1" not in [f.frame_id for f in wh_bundle.frames]

    # Prompt check: VLM-described frame must be included in LLM prompt even beyond 15th position
    captured_prompt: dict[str, str] = {}

    class _CaptureLLM:
        model_name = "mock-llm"

        def generate(self, system_prompt: str, user_prompt: str) -> str:
            captured_prompt["user"] = user_prompt
            return "Grounded answer."

    GroundedSecurityAnalystAgent(repo, llm_client=_CaptureLLM()).ask("What happened?")
    assert "Older frame showing a blue truck at Main Gate." in captured_prompt["user"]


def test_auto_vlm_pipeline_max_3_frames_and_api_failure_resilience(tmp_path: Path) -> None:
    """Normal video analysis describes at most 3 sampled frames and survives API errors."""
    from src.video.ingestion_service import VideoIngestionService

    video_path = tmp_path / "patrol.mp4"
    writer = cv2.VideoWriter(
        str(video_path), cv2.VideoWriter_fourcc(*"mp4v"), 5.0, (160, 120)
    )
    assert writer.isOpened()
    try:
        for _ in range(25):  # 5 seconds -> 5 frames at 1s interval
            writer.write(np.zeros((120, 160, 3), dtype=np.uint8))
    finally:
        writer.release()

    cfg = AppConfig(
        sqlite_db_path=tmp_path / "auto_vlm.db",
        extracted_frames_dir=tmp_path / "frames",
        uploaded_videos_dir=tmp_path / "uploads",
    )
    repo = SQLiteRepository(cfg.sqlite_db_path)
    ing = VideoIngestionService(repo, cfg).ingest_video(video_path, interval_sec=1.0)
    assert ing.frames_extracted == 5

    class _FailingThenOkVLM:
        provider_name = "mock-vlm"
        model_name = "mock-1"
        calls = 0

        def describe_frame(self, image_path: Path, prompt: str = "") -> str:
            self.calls += 1
            if self.calls == 2:
                raise VLMProviderError("Simulated 429 quota error")
            return "Aerial view of asphalt yard."

    vlm = _FailingThenOkVLM()
    svc = FrameDescriptionService(repo, vlm)
    summary = svc.describe_session(ing.session_id, sample_every_n=1, max_frames=3)
    assert summary.frames_evaluated == 3
    assert summary.succeeded_count == 2
    assert summary.failed_count == 1
    assert vlm.calls == 3

    # Re-running with force_rerun=False skips the 2 already-completed frames
    summary2 = svc.describe_session(ing.session_id, sample_every_n=1, max_frames=3)
    assert summary2.cached_skipped_count == 2
