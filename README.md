# SkyGuard AI — Drone Security Video Analytics & Incident Intelligence

SkyGuard AI is a modular Python + Streamlit security video analytics application that ingests recorded aerial/security video, runs **YOLOv8** object detection and **BoT-SORT / ByteTrack** multi-frame object tracking, classifies visual environments using **Google Gemini Vision**, evaluates configurable **security rules** against **Facility Zones**, persists all evidence in **SQLite**, and provides an **evidence-grounded AI Security Analyst** for natural-language investigation.

> **Important Note on Telemetry:** SkyGuard AI currently operates on uploaded/recorded video files paired with **simulated drone telemetry** (`DeterministicTelemetrySimulator`). It does **not** connect to live drone hardware or real GPS feeds. Security events and zone labels are analytical indicators derived from video frames and simulated/configured context.

---

## Problem Statement

Security operators reviewing drone or aerial surveillance footage face three common challenges:
1. **Detection inflation:** Frame-by-frame object detectors count the same physical person or vehicle repeatedly across consecutive frames.
2. **Lack of environmental context:** Raw bounding boxes do not explain *where* an object is (e.g., roadway vs. loading area vs. gate/checkpoint) or whether an alert is a real-world intrusion.
3. **Manual review overhead:** Searching hours of extracted frames and summarizing incidents manually is slow and error-prone.

SkyGuard AI addresses these by separating **frame detections** from **unique tracked objects**, combining **AI scene classification** with **configurable facility zones**, and grounding an **AI Security Analyst** strictly in stored SQLite evidence.

---

## Key Features

- **Video Ingestion & Frame Extraction (`src/video/`):** Validates uploaded `.mp4` / video files via OpenCV, extracts frames at configurable intervals (default `0.5s`), computes deterministic file hashes to prevent duplicate ingestion, and pairs frames with simulated telemetry.
- **YOLOv8 Detection & BoT-SORT / ByteTrack Tracking (`src/vision/`):**
  - Runs `yolov8s.pt` (configurable) with confidence (`0.50`) and NMS IoU (`0.50`) thresholds.
  - Associates detections across frames using **BoT-SORT** (`botsort.yaml`, default) or **ByteTrack**, assigning session-scoped `track_id`s while preserving untracked detections separately.
  - Renders annotated evidence frames with bounding boxes, class labels, confidence scores, and track IDs.
- **Gemini Vision Scene Understanding (`src/vision/vlm.py`):**
  - Classifies sampled frames into 15 environment categories (e.g., `Road / Roadway`, `Loading / Unloading Area`, `Industrial Area`, `Gate / Checkpoint`) with confidence scores and structured scene descriptions.
  - Detects YOLO vs. VLM disagreements and supports near-duplicate frame caching.
- **Security Rule Engine & Incident Consolidation (`src/events/`):**
  - Evaluates restricted-zone presence, after-hours activity, and possible loitering rules against **Facility Zones** (`src/context/`).
  - Consolidates repeated frame-level triggers for the same tracked object into unified security incidents.
  - Defaults unmapped video routes to `"Unknown / Not Configured"` so simulated routes do not fabricate restricted-zone breaches.
- **SQLite Persistence & Frame Search (`src/database/`, `src/indexing/`):**
  - Stores sessions, frames, detections, tracks, telemetry, VLM descriptions, facility zones, security events, and alerts in `data/skyguard.db`.
  - Supports multi-filter search by keyword, object class, minimum confidence, zone, session, and AI scene category.
- **Evidence-Grounded AI Security Analyst (`src/agent/`):**
  - Retrieves relevant SQLite frames, detections, VLM descriptions, and security events, and answers operator questions using Gemini (`gemini-3.5-flash-lite`) or a deterministic **offline fallback** when no API key is configured.
- **7-Page Streamlit SaaS Dashboard (`src/dashboard/`):**
  - **Dashboard**, **Analyze Video**, **Video Report** (Overview, Objects, Timeline, Evidence), **Security Activity**, **Search**, **Facility Zones**, **AI Security Analyst**, plus **Settings**.

---

## Technology Stack

| Layer | Technology |
|---|---|
| **UI / Frontend** | Streamlit (`>=1.39.0`) |
| **Video Processing** | OpenCV (`opencv-python-headless >=4.10.0`) |
| **Object Detection & Tracking** | Ultralytics YOLOv8 (`ultralytics >=8.3.0`), BoT-SORT (`botsort.yaml`), ByteTrack |
| **Scene Understanding & AI Analyst** | Google Gemini API (`gemini-3.5-flash-lite` via REST) + Offline Deterministic Fallback |
| **Database** | SQLite (`data/skyguard.db`) |
| **Data Validation & Config** | Pydantic (`>=2.9.0`), `python-dotenv` (`>=1.0.1`) |
| **Testing** | `pytest` (`>=8.3.0`) |

---

## Architecture Overview

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for detailed component diagrams and data flow.

```
Uploaded Video (.mp4)
   │
   ▼
VideoIngestionService (OpenCV) ──► Extracted Frames + Simulated Telemetry ──► SQLite (frames, telemetry)
   │
   ▼
DetectionInferenceService (YOLOv8 + BoT-SORT) ──► Annotated Frames + Detections ──► SQLite (detections)
   │
   ├──► EventGenerationService (Security Rules + Facility Zones) ──► SQLite (security_events)
   └──► FrameDescriptionService (Gemini Vision) ──► SQLite (frame_descriptions)
   │
   ▼
SessionAnalyticsService / SQLiteFrameSearchService / GroundedSecurityAnalystAgent ──► Streamlit UI
```

---

## Installation & Setup

1. **Clone / open the project directory:**
   ```powershell
   cd "D:\SkyGuard AI"
   ```
2. **Create and activate a virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```
4. **Configure environment variables (`.env`):**
   Create a `.env` file in `D:\SkyGuard AI` (optional for offline mode; required for live Gemini Vision & AI Analyst):
   ```env
   GOOGLE_API_KEY=your_gemini_api_key_here
   LLM_PROVIDER=auto
   VLM_PROVIDER=auto
   VISION_MODEL_NAME=yolov8s.pt
   ENABLE_OBJECT_TRACKING=true
   TRACKER_CONFIG=botsort.yaml
   DEFAULT_FRAME_INTERVAL_SEC=0.5
   ```

---

## How to Run

Start the Streamlit application:
```powershell
.\.venv\Scripts\Activate.ps1
streamlit run app.py --server.headless true --server.port 8501
```
Open `http://localhost:8501` in your browser.

---

## How to Test

Run the full automated test suite:
```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest tests/ -v --tb=short
```
Latest verified result: **114 passed in 19.47s**. See [docs/TESTING.md](docs/TESTING.md) for details.

---

## Example Workflow

1. Navigate to **Analyze Video** in the sidebar.
2. Upload an `.mp4` video (or select an existing uploaded video), keep the default `0.5s` sampling interval and `botsort.yaml` tracker, and click **Analyze Video**.
3. Open **Video Report** to inspect:
   - **Overview:** Narrative summary, canonical KPIs (Unique Tracked Objects, Total Frame Detections, Untracked Detections), and AI Environment Overview.
   - **Objects:** Per-class breakdown and track histories.
   - **Timeline:** Chronological AI scene transitions and consolidated security incidents.
   - **Evidence:** Annotated frames with bounding boxes, track IDs, and AI scene captions.
4. Use **Search** to filter frames by object class (`person`, `car`, `truck`) or AI scene category.
5. Open **AI Security Analyst** to ask natural-language questions such as *"What security incidents occurred?"* or *"What environment is visible?"*.

---

## Limitations

SkyGuard AI uses **simulated drone telemetry**, has **no live drone/GPS hardware integration**, and treats all security alerts as **analytical indicators** rather than confirmed real-world intrusions. See [docs/LIMITATIONS.md](docs/LIMITATIONS.md) for a complete, honest breakdown.
