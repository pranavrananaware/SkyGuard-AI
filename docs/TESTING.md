# SkyGuard AI — Testing & Validation

## 1. Test Strategy

SkyGuard AI uses a three-layer testing strategy:
1. **Unit & Integration Tests (`pytest`):** Deterministic tests using temporary SQLite databases (`tmp_path`), mocked/offline VLM and LLM providers, and synthetic + real video fixtures.
2. **End-to-End Pipeline Validation (`scripts/validate_e2e.py`):** Runs the full ingestion → YOLOv8 + BoT-SORT → Security Rules → Gemini Vision → Aggregation pipeline on real `.mp4` videos.
3. **Live Browser Verification:** End-to-end UI verification of all 7 Streamlit pages (`http://localhost:8501`) with zero uncaught exceptions.

---

## 2. Test Commands

Run the complete automated test suite:
```powershell
cd "D:\SkyGuard AI"
.\.venv\Scripts\Activate.ps1
python -m pytest tests/ -v --tb=short
```

Run a specific test file or test case:
```powershell
python -m pytest tests/test_final_consistency_fixes.py -v
```

---

## 3. Actual Test Results

- **Latest Full Run:** **114 passed in 19.47s** (`python -m pytest tests/ -v --tb=short`).
- **Test Suite Coverage (21 test files):**
  - `test_phase1_structure.py` – Module imports and package structure.
  - `test_phase2_database_and_indexing.py` – SQLite schema, CRUD, and frame/detection persistence.
  - `test_phase3_video_and_telemetry.py` – OpenCV frame extraction, duplicate hashing, and simulated telemetry.
  - `test_phase4_object_detection.py` – YOLOv8 detection, confidence filtering, and annotated frame generation.
  - `test_phase5_facility_zones.py` & `test_phase5_security_events.py` – Facility zone CRUD, geofencing prep, and security rule evaluation.
  - `test_phase6_agent_and_summarization.py` – Evidence retrieval, offline fallback, LLM mode, and patrol summarization.
  - `test_phase7_vlm_integration.py` – Gemini Vision integration, caching, disagreement detection, and error resilience.
  - `test_phase8_e2e_scenarios.py` – End-to-end security scenarios.
  - `test_object_tracking.py`, `test_global_tracking_overhaul.py`, `test_tracking_e2e_improvements.py` – BoT-SORT/ByteTrack persistence, session-scoped track IDs, and 100-frame unique object counting.
  - `test_detection_filtering_and_nms.py` – COCO class filtering, NMS IoU, and uncertain detection handling.
  - `test_incident_consolidation_and_audit.py` – Track-based incident consolidation and timezone schedules.
  - `test_scene_understanding.py` – AI scene classification, environment summary, near-duplicate caching, and unmapped route safety.
  - `test_cleanup_all_analyses.py` – Safe deletion of analysis history while preserving zones and uploaded videos.
  - `test_final_consistency_fixes.py` – Canonical metric consistency across Overview/KPIs/Objects, track class consistency, session-scoped track IDs, and Gemini truncation notice.

---

## 4. Manual Browser Verification

Verified on the live Streamlit server (`http://localhost:8501`) with **zero Streamlit exceptions**:
- **Dashboard:** Verified global KPIs (`8` Videos Analyzed, `107` Unique Tracked Objects, `64` Security Incidents, `903` total frame detections, `276` untracked).
- **Analyze Video:** Verified upload dropzone, Advanced Settings, and Analyzed Video selector.
- **Video Report (`17450865_3840_2160_50fps.mp4`):** Verified Overview narrative, KPI cards, and Objects tab all report `20` unique tracked objects, `186` total detections (`181` security-relevant + `5` other), and `45` untracked detections, with per-class unique counts summing to `20` (`14 + 2 + 3 + 1`).
- **Security Activity:** Verified `64` consolidated incidents (`Critical: 1`, `High: 26`, `Medium: 37`, `Low: 0`).
- **Search:** Verified scoped KPI labels (`Unique Objects (This Page)`, `Matching Frames (Total)`, `Detections (This Page)`), `Car` quick filter, and `Clear` button reset.
- **Facility Zones:** Verified `7` configured zones (`7` enabled, `5` High/Critical).
- **AI Security Analyst:** Verified `"What security incidents occurred?"` returns SQLite-grounded evidence, explicit simulated telemetry disclaimers, and explicit truncation notice when hitting the output limit.

---

## 5. Known Testing Limitations

- Live Gemini VLM/LLM calls depend on network connectivity and API quota; automated unit tests mock or disable live LLM calls (`llm_provider="offline"`) for determinism.
- Streamlit UI layout and visual rendering are verified via headless browser inspection rather than automated Playwright/Selenium pixel-diff tests.
