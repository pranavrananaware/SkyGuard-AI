# SkyGuard AI — Drone Security Analyst Agent
**AI Engineer Assignment — Technical Implementation & Evaluation Report**

- **Candidate:** Pranav Rananaware
- **Date:** November 30, 2026
- **Version:** 1.0
- **Application:** Python 3.12 + Streamlit (`http://localhost:8501`)

---

## Table of Contents
1. Cover Page
2. Executive Summary
3. Problem Statement & Feature Specification
4. Requirements Traceability Matrix
5. System Architecture
6. Technology Stack & Design Decisions
7. Video Ingestion & Processing
8. Object Detection & Tracking
9. Scene Understanding & Context
10. Security Event Detection & Alerts
11. Frame-by-Frame Indexing & Search
12. AI Security Analyst
13. Database Design & Data Model
14. Testing & Quality Assurance
15. Experimental Results & Scalability
16. AI-Assisted Development Workflow
17. Assumptions & Limitations
18. Future Improvements
19. Demonstration Videos
20. Conclusion & References

---

## 2. Executive Summary
SkyGuard AI is an AI-powered Drone Security Analyst Agent prototype built with Python, Streamlit, OpenCV, Ultralytics YOLOv8, BoT-SORT/ByteTrack tracking, SQLite, and Google Gemini Vision/LLM. It ingests recorded aerial/security video, separates **raw frame detections** from **unique tracked objects** and **untracked detections**, classifies visual environments into 15 scene categories, evaluates configurable **security rules** against **Facility Zones**, persists all evidence in **SQLite**, and provides an **evidence-grounded AI Security Analyst** with deterministic offline fallback.

- **Testing:** `114` automated `pytest` tests passed in `19.47s`; all `7` Streamlit navigation pages plus Settings verified in-browser with zero Streamlit exceptions.
- **Key Limitations:** Uses **simulated drone telemetry** (`DeterministicTelemetrySimulator`), has **no live drone/GPS integration**, and treats all security alerts as **analytical indicators** requiring human review.

---

## 3. Problem Statement & Feature Specification
Automated drone-based property monitoring helps security teams review large facilities without manual frame-by-frame inspection. Key functional requirements implemented:
1. **Automated Video & Telemetry Ingestion:** Extract frames at configurable intervals (`0.5s` default) with SHA-256 deduplication and simulated telemetry.
2. **Object Detection, Tracking & Scene Context:** Detect security-relevant objects (`YOLOv8s`), associate tracks (`BoT-SORT`), and classify environments (`Gemini Vision`).
3. **Frame-by-Frame Indexing, Search & AI Analyst:** Persist all records in SQLite for multi-filter historical search and evidence-grounded natural-language Q&A.

Non-functional considerations: reliability (offline fallback, schema migrations), traceability (canonical `SessionAnalyticsService` metrics), maintainability (modular `src/` packages), and processing performance.

---

## 4. Requirements Traceability Matrix

| Assignment Requirement | SkyGuard AI Implementation | Evidence / Source | Status | Notes / Limitations |
|---|---|---|---|---|
| Simulated drone telemetry processing | `DeterministicTelemetrySimulator` generates GPS, altitude, speed, heading, battery, and zone per frame | `src/telemetry/simulator.py` | **Implemented** | Simulated telemetry only; not real drone GPS |
| Video-frame processing | `OpenCVVideoProcessor` + `VideoIngestionService` extracts `.jpg` frames at `0.5s` default | `src/video/processor.py`, `ingestion_service.py` | **Implemented** | Uploaded/recorded video files only (`.mp4`, etc.) |
| Live drone connectivity | None | N/A | **Not Implemented** | Prototype operates on recorded files |
| Object and event analysis | `YOLODetector` (`yolov8s.pt`) + `YOLOObjectTracker` (`botsort.yaml`/`bytetrack.yaml`) + `RuleEvaluationService` | `src/vision/`, `src/events/` | **Implemented** | Track IDs are session-scoped associations, not physical identities |
| Contextual logging | `FrameDescriptionService` (`GeminiVLMProvider`) logs scene category, confidence, features, and YOLO/VLM disagreements | `src/vision/vlm.py` | **Implemented** | Requires `GOOGLE_API_KEY`; falls back to `Unknown` offline |
| Predefined security/safety alert rules | Restricted zone, after-hours activity, and possible loitering rules + incident consolidation | `src/events/rules.py`, `service.py` | **Implemented** | Alerts are analytical indicators, not confirmed breaches |
| Frame-by-frame indexing & search | SQLite `frames`, `detections`, `frame_descriptions` + `SQLiteFrameSearchService` | `src/database/schema.py`, `src/indexing/search.py` | **Implemented** | Supports keyword, class, confidence, zone, session, scene filters |
| Feature specification & Architecture | Documented in `README.md` and `docs/ARCHITECTURE.md` | `README.md`, `docs/ARCHITECTURE.md` | **Implemented** | Grounded in actual `src/` |
| AI-generated component | Gemini Vision scene classification + `GroundedSecurityAnalystAgent` | `src/vision/vlm.py`, `src/agent/analyst.py` | **Implemented** | Includes deterministic `offline_fallback` |
| QA test cases & Testing docs | 21 `pytest` files (114 tests passed in 19.47s) + `docs/TESTING.md` | `tests/`, `docs/TESTING.md` | **Implemented** | Automated unit/integration + manual browser verification |
| README and setup instructions | Installation, `.env`, run, and test instructions | `README.md` | **Implemented** | Verified against `requirements.txt` |
| Design artifacts & PDF report | `docs/ARCHITECTURE.md`, `docs/FINAL_REPORT.md`, `docs/SkyGuard_AI_Final_Report.pdf` | `docs/` | **Implemented** | Includes 14 genuine screenshots |
| Demonstration videos | Placeholders prepared in Section 19 | `docs/FINAL_REPORT.md` §19 | **Pending Submission** | Screen recordings & Google Drive links pending |

---

## 5. System Architecture
(See `docs/ARCHITECTURE.md` and Section 5 of the PDF for the full architecture diagram and synchronous/asynchronous/API-dependent breakdown.)

---

## 6. Technology Stack & Design Decisions
- **Python 3.12 + Streamlit (`>=1.39.0`):** 7-page interactive dashboard.
- **OpenCV (`>=4.10.0`):** Frame extraction (`0.5s` default, `max_frames_per_patrol=300`, `max_video_size_mb=200`).
- **Ultralytics YOLOv8 (`yolov8s.pt`):** `confidence_threshold=0.50`, `iou_threshold=0.50`, `imgsz=800`.
- **BoT-SORT (`botsort.yaml`, default) / ByteTrack:** Session-scoped multi-frame tracking.
- **Google Gemini (`gemini-3.5-flash-lite`):** Structured JSON scene classification + grounded Q&A (`maxOutputTokens=2048`).
- **SQLite (`data/skyguard.db`):** 8-table relational store with foreign keys and indexes.
- **Pydantic (`>=2.9.0`) & Pytest (`>=8.3.0`):** Data validation and 114 automated tests.

---

## 7. Video Ingestion & Processing
- ![Analyze Video](screenshots/analyze_video.png)
- ![Video Report Overview](screenshots/video_report.png)

---

## 8. Object Detection & Tracking
- ![Objects Tab](screenshots/video_report_objects.png)
- ![Container Yard Tracking](screenshots/tracking_container_yard.jpg)
- ![Roadway Tracking](screenshots/tracking_roadway.jpg)

---

## 9. Scene Understanding & Context
- ![Timeline Tab](screenshots/video_report_timeline.png)
- ![Evidence Tab](screenshots/video_report_evidence.png)

---

## 10. Security Event Detection & Alerts
- ![Security Activity](screenshots/security_activity.png)
- ![Facility Zones](screenshots/facility_zones.png)

---

## 11. Frame-by-Frame Indexing & Search
- ![Search](screenshots/search.png)

---

## 12. AI Security Analyst
- ![AI Security Analyst](screenshots/ai_analyst.png)

---

## 13. Database Design & Data Model
8 SQLite tables in `src/database/schema.py`: `monitoring_sessions`, `telemetry`, `frames`, `detections`, `security_events`, `facility_zones`, `frame_descriptions`, `alerts`.

---

## 14. Testing & Quality Assurance
- **Automated Suite:** `114 passed in 19.47s` (`python -m pytest tests/ -v --tb=short`).
- **Browser Verification:** All 7 pages + Settings (`docs/screenshots/settings.png`) verified at `http://localhost:8501` with zero Streamlit exceptions.

---

## 15. Experimental Results & Scalability
Three real `.mp4` videos validated:
- `17450865_3840_2160_50fps.mp4`: 31 frames, 186 detections (181 security-relevant, 5 other), 20 unique tracked objects, 45 untracked, 75.8% association, 0 incidents, 100% `Road / Roadway`.
- `6585382-uhd_2560_1440_30fps.mp4`: 23 frames, 117 detections, 18 unique tracked objects, 43 untracked, 63.2% association, 1 `MEDIUM` `POSSIBLE_LOITERING` incident, 75% `Loading / Unloading Area` / 25% `Industrial Area`.
- `3622523-uhd_2562_1440_30fps.mp4`: 39 frames, 113 detections, 13 unique tracked objects, 16 untracked, 85.8% association, 0 incidents, 100% `Gate / Checkpoint`.

---

## 16. AI-Assisted Development Workflow
Documented in `docs/FINAL_REPORT.md` and PDF Section 16 (Google Gemini `gemini-3.5-flash-lite` in-app; Antigravity AI coding assistant for implementation, debugging, regression testing, and documentation with human validation).

---

## 17. Assumptions & Limitations
See `docs/LIMITATIONS.md` and PDF Section 17.

---

## 18. Future Improvements
Live RTSP/MAVLink/DJI SDK telemetry, polygon geofencing, vector search, background job queue, and formal scalability benchmarking.

---

## 19. Demonstration Videos
1. **Video 1 — Video Processing and Object Detection:** `[Google Drive Link Placeholder]` (Voiceover required)
2. **Video 2 — Security Analyst and Contextual Reasoning:** `[Google Drive Link Placeholder]` (Voiceover required)
3. **Video 3 — Scalability Testing and Innovative Features:** `[Google Drive Link Placeholder]` (Voiceover required)

---

## 20. Conclusion & References
References: `README.md`, `docs/ARCHITECTURE.md`, `docs/TESTING.md`, `docs/LIMITATIONS.md`, `src/`, `tests/`.
