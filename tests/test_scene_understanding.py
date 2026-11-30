"""Tests for AI scene classification, caching, environment summary, search, and zone distinction."""

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from src.database.models import FrameRecord, MonitoringSession, ObjectDetection
from src.database.repository import SQLiteRepository
from src.events.models import SecurityRuleConfig
from src.events.rules import RuleEvaluationService
from src.indexing.aggregation import SessionAnalyticsService
from src.indexing.search import FrameSearchQuery, SQLiteFrameSearchService
from src.telemetry.simulator import SIMULATED_ROUTES
from src.vision.vlm import FrameDescriptionService, VLMProviderError


class _FakeSceneVLM:
    def __init__(self, responses: list[str] | None = None, fail: bool = False) -> None:
        self.calls: int = 0
        self.responses = responses or []
        self.fail = fail

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return "gemini-3.5-flash-lite"

    def describe_frame(self, image_path: Path, prompt: str = "") -> str:
        self.calls += 1
        if self.fail:
            raise VLMProviderError("Simulated Gemini rate limit (HTTP 429)")
        idx = min(self.calls - 1, len(self.responses) - 1)
        return self.responses[idx]


def _seed_session(repo: SQLiteRepository, tmp_path: Path, n_frames: int = 3, distinct: bool = True) -> list[str]:
    repo.create_session(
        MonitoringSession(
            session_id="sess-scene",
            drone_id="DRONE-01",
            name="Scene Test",
            status="completed",
            started_at="2026-11-30T10:00:00Z",
            is_simulated=True,
            created_at="2026-11-30T10:00:00Z",
        )
    )
    fids: list[str] = []
    for i in range(1, n_frames + 1):
        img_path = tmp_path / f"f{i}.jpg"
        img = np.full((120, 160, 3), 20 if not distinct else (i * 70) % 255, dtype=np.uint8)
        if distinct:
            cv2.rectangle(img, (10 * i, 10), (40 * i, 90), (255, 255, 255), -1)
        cv2.imwrite(str(img_path), img)
        fid = f"sess-scene-f{i:04d}"
        fids.append(fid)
        repo.insert_frame(
            FrameRecord(
                frame_id=fid,
                session_id="sess-scene",
                drone_id="DRONE-01",
                frame_number=i,
                timestamp=f"2026-11-30T10:00:0{i}Z",
                image_path=str(img_path),
                latitude=0.0,
                longitude=0.0,
                altitude=35.0,
                zone="Unknown / Not Configured",
                processing_status="completed",
                created_at="2026-11-30T10:00:00Z",
            )
        )
    return fids


def test_scene_classification_persistence_environment_summary_and_search(tmp_path: Path) -> None:
    """Structured JSON scene classification persists, aggregates percentages/timeline, and is searchable."""
    repo = SQLiteRepository(tmp_path / "scene.db")
    repo.initialize()
    _seed_session(repo, tmp_path, n_frames=3, distinct=True)

    r1 = json.dumps(
        {
            "scene_category": "Road / Roadway",
            "description": "Asphalt road with two cars.",
            "confidence": 0.91,
            "features": {"roads_pathways": "2-lane asphalt road"},
        }
    )
    r2 = json.dumps(
        {
            "scene_category": "Industrial Area",
            "description": "Industrial yard with trucks and metal warehouse buildings.",
            "confidence": 0.86,
            "features": {"buildings_structures": "metal warehouse"},
        }
    )
    r3 = json.dumps(
        {
            "scene_category": "Road / Roadway",
            "description": "Roadway exit.",
            "confidence": 0.88,
            "features": {"roads_pathways": "asphalt exit"},
        }
    )
    vlm = _FakeSceneVLM(responses=[r1, r2, r3])
    batch = FrameDescriptionService(repo, vlm).describe_session(
        "sess-scene", sample_every_n=1, max_frames=5, deduplicate_similar_frames=True
    )
    assert batch.succeeded_count == 3
    assert vlm.calls == 3

    agg = SessionAnalyticsService(repo).aggregate_session("sess-scene")
    assert agg is not None and agg.environment is not None
    env = agg.environment
    assert env.classified_frames_count == 3
    assert env.dominant_scene == "Road / Roadway"
    pct_by_cat = {cat: pct for cat, _, pct in env.scene_breakdown}
    assert pct_by_cat["Road / Roadway"] == pytest.approx(66.7, abs=0.1)
    assert pct_by_cat["Industrial Area"] == pytest.approx(33.3, abs=0.1)
    assert len(env.scene_timeline) == 3  # Road -> Industrial -> Road

    # Search by AI scene category
    res = SQLiteFrameSearchService(repo).search_frames(
        FrameSearchQuery(scene_category="Industrial Area")
    )
    assert res.total_count == 1
    assert res.results[0].frame.frame_id == "sess-scene-f0002"


def test_near_duplicate_frames_skip_duplicate_vlm_calls_and_cache(tmp_path: Path) -> None:
    """Nearly identical consecutive frames reuse previous scene classification without extra API calls."""
    repo = SQLiteRepository(tmp_path / "dup_scene.db")
    repo.initialize()
    _seed_session(repo, tmp_path, n_frames=3, distinct=False)

    r1 = json.dumps(
        {
            "scene_category": "Parking Area",
            "description": "Paved parking lot with marked spaces.",
            "confidence": 0.84,
            "features": {"parking_areas": "marked spaces"},
        }
    )
    vlm = _FakeSceneVLM(responses=[r1])
    batch = FrameDescriptionService(repo, vlm).describe_session(
        "sess-scene", sample_every_n=1, max_frames=5, deduplicate_similar_frames=True
    )
    assert vlm.calls == 1
    assert batch.succeeded_count == 1
    assert batch.cached_skipped_count == 2


def test_unknown_missing_and_api_failure_handling(tmp_path: Path) -> None:
    """Plain-text/unknown VLM responses, missing descriptions, and API failures are handled safely."""
    repo = SQLiteRepository(tmp_path / "fail_scene.db")
    repo.initialize()
    fids = _seed_session(repo, tmp_path, n_frames=2, distinct=True)

    # 1. Missing descriptions -> EnvironmentSummary reports Unknown safely
    agg_empty = SessionAnalyticsService(repo).aggregate_session("sess-scene")
    assert agg_empty is not None and agg_empty.environment is not None
    assert agg_empty.environment.dominant_scene == "Unknown"
    assert agg_empty.environment.classified_frames_count == 0

    # 2. API failure -> marks failed without crashing
    failing_vlm = _FakeSceneVLM(fail=True)
    rec_fail = FrameDescriptionService(repo, failing_vlm).describe_frame(fids[0])
    assert rec_fail.processing_status == "failed"
    assert "429" in (rec_fail.error_details or "")

    # 3. Non-JSON plain-text response -> falls back to Unknown scene_category
    plain_vlm = _FakeSceneVLM(responses=["Blurry aerial view."])
    rec_plain = FrameDescriptionService(repo, plain_vlm).describe_frame(fids[1])
    assert rec_plain.processing_status == "completed"
    assert rec_plain.scene_category == "Unknown"
    assert rec_plain.scene_confidence == 0.0


def test_unmapped_route_never_triggers_fake_restricted_zone() -> None:
    """Default 'unmapped' route uses 'Unknown / Not Configured' and never falsely triggers Restricted Zone alerts."""
    assert "unmapped" in SIMULATED_ROUTES
    assert all(wp.zone == "Unknown / Not Configured" for wp in SIMULATED_ROUTES["unmapped"].waypoints)

    frame = FrameRecord(
        frame_id="f-unmapped",
        session_id="s-unmapped",
        drone_id="D1",
        frame_number=1,
        timestamp="2026-11-30T12:00:00Z",  # Daytime within operating hours
        latitude=0.0,
        longitude=0.0,
        altitude=35.0,
        zone="Unknown / Not Configured",
        created_at="2026-11-30T12:00:00Z",
    )
    det = ObjectDetection(
        detection_id="d-unmapped",
        frame_id="f-unmapped",
        object_label="person",
        confidence=0.90,
        created_at="2026-11-30T12:00:00Z",
    )
    from src.database.models import FrameWithDetections

    events = RuleEvaluationService(
        SecurityRuleConfig(restricted_zones=("Main Gate", "Warehouse"))
    ).evaluate_session("s-unmapped", [FrameWithDetections(frame=frame, detections=[det])], zone_source="Simulated")
    assert events == []
