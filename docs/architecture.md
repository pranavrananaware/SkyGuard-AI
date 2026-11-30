# SkyGuard AI — System Architecture

This document describes the implemented architecture of SkyGuard AI (`D:\SkyGuard AI`) based on the actual codebase in `src/`.

---

## 1. High-Level System Architecture

```mermaid
flowchart TD
    UI["Streamlit Dashboard (app.py / src/dashboard/)"]
    CFG["AppConfig (src/config.py)"]

    ING["VideoIngestionService (src/video/ingestion_service.py)"]
    TEL["DeterministicTelemetrySimulator (src/telemetry/simulator.py)"]
    DET["DetectionInferenceService (src/vision/inference_service.py)"]
    YOLO["YOLODetector + YOLOObjectTracker (src/vision/)"]
    VLM["FrameDescriptionService (src/vision/vlm.py)"]
    EVT["EventGenerationService (src/events/service.py)"]
    ZONE["FacilityZoneRepository (src/context/zone_repository.py)"]

    DB[("SQLite Database (data/skyguard.db)")]
    AGG["SessionAnalyticsService (src/indexing/aggregation.py)"]
    SRC["SQLiteFrameSearchService (src/indexing/search.py)"]
    SUM["SQLitePatrolSummarizer (src/summarization/summarizer.py)"]
    AGT["GroundedSecurityAnalystAgent (src/agent/analyst.py)"]

    UI --> CFG
    UI --> ING
    UI --> DET
    UI --> VLM
    UI --> EVT
    UI --> AGG
    UI --> SRC
    UI --> SUM
    UI --> AGT

    ING --> TEL
    ING --> DB
    DET --> YOLO
    DET --> DB
    VLM --> DB
    EVT --> ZONE
    EVT --> DB
    ZONE --> DB
    AGG --> DB
    SRC --> DB
    SUM --> AGG
    SUM --> DB
    AGT --> DB
```

---

## 2. Video Ingestion & Frame Extraction

- **Module:** `src/video/processor.py`, `src/video/ingestion_service.py`
- **Process:**
  1. `OpenCVVideoProcessor.extract_metadata()` validates the video file size (`max_video_size_mb = 200`), duration, FPS, resolution, and computes a SHA-256 file hash.
  2. `VideoIngestionService.build_session_id()` generates a deterministic session ID (`vid-<hash[:12]>-<interval>s-<route_id>`) to support duplicate detection (`skip` or `replace`).
  3. `OpenCVVideoProcessor.extract_frames()` samples frames at `interval_sec` (default `0.5s`, up to `max_frames_per_patrol = 300`) and writes `.jpg` files to `data/frames/<session_id>/`.
  4. `DeterministicTelemetrySimulator` generates simulated GPS (`latitude`, `longitude`, `altitude`, `zone`) per frame. The default UI route `"unmapped"` assigns `zone = "Unknown / Not Configured"` so unconfigured videos do not trigger false restricted-zone alerts.
  5. `SQLiteRepository.insert_frame_and_telemetry()` persists `monitoring_sessions`, `frames`, and `telemetry` rows.

---

## 3. Object Detection & Tracking

- **Module:** `src/vision/yolo_detector.py`, `src/vision/tracker.py`, `src/vision/inference_service.py`, `src/vision/annotator.py`
- **Detection:** `YOLODetector` runs `yolov8s.pt` (default) with `confidence_threshold = 0.50`, `iou_threshold = 0.50`, and `imgsz = 800`. Low-confidence detections below threshold can be tagged `uncertain` and excluded from confirmed counts and security events.
- **Tracking:** When `enable_object_tracking = True` (default), `YOLOObjectTracker` runs Ultralytics tracking using `botsort.yaml` (default) or `bytetrack.yaml`.
  - Track IDs are **session-scoped** (`(session_id, track_id)`).
  - Unassociated detections (`track_id = None`) are preserved as **untracked detections** rather than dropped.
  - `compute_session_tracking_analytics()` groups detections by `track_id` within a session and assigns each track its dominant `object_label` so a single physical track is never double-counted across classes.
- **Annotation:** `src/vision/annotator.py` draws bounding boxes, class labels, confidence percentages, and `#<track_id>` (or `untracked`) onto copies in `data/annotated/<session_id>/`, preserving original extracted frames.

---

## 4. Scene Understanding (Gemini Vision)

- **Module:** `src/vision/vlm.py`
- **Process:**
  1. `FrameDescriptionService.describe_session()` samples frames (default `sample_every_n = 3`, `max_frames = 10` in config; capped at 6 in UI auto-run).
  2. Sends base64-encoded frames to `GeminiVLMProvider` (`gemini-3.5-flash-lite`) with `DEFAULT_VLM_PROMPT`, requesting structured JSON: `scene_category` (from 15 categories including `Road / Roadway`, `Loading / Unloading Area`, `Industrial Area`, `Gate / Checkpoint`, `Unknown`), `scene_confidence`, `description`, and `scene_features`.
  3. `_parse_vlm_scene_response()` parses the JSON (with safe fallback to `Unknown` for plain-text or malformed responses).
  4. `detect_yolo_vlm_disagreement()` cross-checks VLM descriptions against stored YOLO detections.
  5. Optional near-duplicate frame caching (`_frames_nearly_identical` via 64x36 grayscale MAD `< 4.0`) skips redundant API calls on static scenes.

---

## 5. Security Rule Engine & Facility Zones

- **Modules:** `src/context/zone_repository.py`, `src/events/rules.py`, `src/events/service.py`
- **Facility Zones:** Stored in `facility_zones` with `zone_type`, `security_level` (`Low`, `Medium`, `High`, `Critical`), `enabled`, and `rules_json`. Default zones are seeded on startup.
- **Rule Evaluation (`RuleEvaluationService`):**
  - **Restricted Zone:** Triggers if a `person` or vehicle is detected in a `High`/`Critical` enabled zone (explicitly excludes `"Unknown / Not Configured"`).
  - **After-Hours Activity:** Triggers outside `operating_hours_start`–`operating_hours_end` (`06:00`–`20:00` UTC by default).
  - **Possible Loitering:** Triggers when a tracked object persists across multiple frames/duration thresholds.
- **Incident Consolidation (`consolidate_security_incidents`):** Groups repeated frame-level triggers for the same tracked object/zone into unified incidents with `occurrence_count`, `start_timestamp`, `end_timestamp`, and `evidence_image_path`.

---

## 6. Database, Aggregation & Search

- **Schema (`src/database/schema.py`):** 8 SQLite tables: `monitoring_sessions`, `telemetry`, `frames`, `detections`, `security_events`, `facility_zones`, `frame_descriptions`, `alerts`.
- **Canonical Aggregation (`SessionAnalyticsService` in `src/indexing/aggregation.py`):**
  - Single source of truth for `total_frame_detections`, `unique_tracked_objects`, `untracked_detections`, `tracking_association_pct`, `class_breakdown`, and `environment` (`EnvironmentSummary` + `SceneTimelineEntry`).
  - `SQLitePatrolSummarizer` (`src/summarization/summarizer.py`) uses `SessionAnalyticsService` totals directly so Overview narratives, KPI cards, and the Objects tab always agree.
- **Search (`SQLiteFrameSearchService` in `src/indexing/search.py`):** Queries `frames` joined with `detections` and `frame_descriptions`, supporting filters for keyword, object class, minimum confidence, zone, session, and `scene_category`.

---

## 7. AI Security Analyst Workflow

- **Modules:** `src/agent/retriever.py`, `src/agent/analyst.py`
- **Workflow:**
  1. `GroundedSecurityAnalystAgent.ask(question)` parses the question into structured filters (`_parse_question_to_query`).
  2. `SQLiteEvidenceRetriever` fetches matching `EvidenceFrame`s (with detections and VLM descriptions) and `SecurityEventRecord`s from SQLite.
  3. If a live LLM client (`GeminiLLMClient`) is configured, it sends `SYSTEM_PROMPT` + formatted evidence (`maxOutputTokens: 2048`). If `finishReason == "MAX_TOKENS"`, an explicit truncation notice is appended.
  4. If no API key is configured (`llm_provider="offline"`) or an API error occurs, `_build_offline_answer()` generates a deterministic, evidence-grounded response.
  5. All responses explicitly distinguish simulated telemetry from verified real-world locations.
