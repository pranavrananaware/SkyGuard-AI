# SkyGuard AI — Drone Security Video Analytics & Incident Intelligence

SkyGuard AI is a modular Python and Streamlit-based security video analytics application designed to transform recorded aerial and surveillance footage into searchable security information.

The system combines **YOLOv8 object detection**, **BoT-SORT / ByteTrack multi-object tracking**, **Google Gemini Vision scene understanding**, configurable **security rules and Facility Zones**, **SQLite evidence storage**, and an **evidence-grounded AI Security Analyst** for natural-language investigation.

> **Important — Telemetry and Prototype Scope**
>
> SkyGuard AI currently analyzes uploaded or recorded video files paired with simulated drone telemetry through `DeterministicTelemetrySimulator`. It does not connect to live drone hardware, real GPS feeds, or an operational drone fleet. Security events and zone labels are analytical indicators derived from video frames and simulated or configured context, not confirmation of real-world security breaches.

---

## Project Resources

| Resource | Description |
|---|---|
| [GitHub Repository](https://github.com/pranavrananaware/SkyGuard-AI) | Private project source code |
| [Demo Video 1 — Video Processing & Object Tracking](https://drive.google.com/file/d/1RZQxf6V5N60tA-USwF3-JMjUWh_EnEwq/view) | Video ingestion, object detection, tracking, and evidence |
| [Demo Video 2 — Scene Understanding & AI Investigation](https://drive.google.com/file/d/1fcDXVQb4k-oeLL_ADiVuuXcC3XgUj1Xj/view) | Contextual analysis, security incidents, and AI Security Analyst |
| [Demo Video 3 — Search, Analytics & Architecture](https://drive.google.com/file/d/13xTdZ3RqWLJltWqtt5rwoJ2qYtYS9naS/view) | Frame search, analytics, Facility Zones, and system architecture |
| [Architecture Documentation](docs/ARCHITECTURE.md) | Component architecture and processing flow |
| [Testing Documentation](docs/TESTING.md) | Automated testing information |
| [Limitations](docs/LIMITATIONS.md) | Current prototype limitations |
| Final Report (PDF) | Add the Google Drive link to the final report |

> **Demo access:** The Google Drive videos should be shared with viewer access enabled so the FlytBase evaluator can open them.

---

## Problem Statement

Security operators reviewing drone or aerial surveillance footage face several challenges:

1. **Detection inflation:** Frame-by-frame object detectors can count the same physical person or vehicle repeatedly across consecutive frames.
2. **Lack of environmental context:** Raw bounding boxes do not explain whether an object is in a roadway, loading area, industrial area, or gate/checkpoint.
3. **Manual review overhead:** Searching extracted frames, identifying relevant activity, and summarizing incidents manually can be time-consuming.
4. **Difficult investigation:** Operators need a way to search recorded footage and retrieve relevant evidence without manually reviewing every frame.

SkyGuard AI addresses these challenges by separating frame-level detections from unique tracked objects, adding scene context, evaluating configurable security rules, indexing video evidence, and grounding AI-assisted investigation in stored application data.

---

## Key Features

### 1. Video Ingestion and Frame Extraction

`src/video/`

- Accepts uploaded recorded video files and validates them using OpenCV.
- Extracts frames at configurable intervals, with a default sampling interval of 0.5 seconds.
- Computes deterministic file hashes to help prevent duplicate ingestion.
- Associates extracted frames with simulated telemetry.
- Stores video session and frame information for subsequent analysis.

### 2. YOLOv8 Object Detection and Multi-Object Tracking

`src/vision/`

- Uses pretrained YOLOv8 models for object detection.
- Supports configurable detection confidence and NMS IoU thresholds.
- Uses BoT-SORT as the default tracker and supports ByteTrack.
- Assigns session-scoped tracking IDs where associations can be established.
- Preserves untracked detections separately when tracking association is unavailable.
- Generates annotated evidence frames with bounding boxes, object classes, confidence scores, and tracking IDs.

**Important metric distinction:**

- Total detections represent object observations across processed frames.
- Unique tracked objects represent distinct tracking IDs within a video session.
- Tracking IDs are temporary associations and do not identify real-world individuals.

### 3. Gemini Vision Scene Understanding

`src/vision/vlm.py`

- Generates contextual descriptions for selected sampled video frames using a vision-language model.
- Classifies visual environments into supported scene categories, including:
  - Road / Roadway
  - Industrial Area
  - Warehouse
  - Parking
  - Building Entrance
  - Gate / Checkpoint
  - Loading / Unloading
  - Construction Site
  - Residential
  - Open Ground
  - Agricultural
  - Commercial
  - Other
  - Unknown
- Stores scene descriptions, confidence information, and structured scene features.
- Supports near-duplicate frame filtering and caching.
- Provides additional context beyond object detection results.

The vision-language model processes selected frames rather than independently analyzing every extracted frame.

### 4. Security Rule Engine and Incident Consolidation

`src/events/` and `src/context/`

- Evaluates configurable security rules against available video and contextual information.
- Supports restricted-zone presence, after-hours activity, and possible loitering scenarios.
- Supports configurable Facility Zones and rule severity.
- Consolidates repeated frame-level triggers into incidents where supported by object tracking.
- Stores timestamps, object information, descriptions, severity, and supporting evidence.
- Avoids assigning fabricated facility locations when the video route is not mapped.

Unmapped locations remain `Unknown / Not Configured` rather than being automatically treated as restricted areas.

### 5. SQLite Persistence and Frame Search

`src/database/` and `src/indexing/`

Stores application information including:

- Video sessions
- Extracted frames
- Object detections
- Tracking information
- Telemetry
- Scene descriptions
- Facility Zones
- Security events and incidents

The search functionality supports filters such as:

- Keyword
- Object class
- Minimum confidence
- Zone
- Video session
- AI scene category

Operators can retrieve relevant frames and inspect their associated evidence.

### 6. Evidence-Grounded AI Security Analyst

`src/agent/`

- Provides a natural-language interface for investigating analyzed video sessions.
- Retrieves relevant information from stored SQLite records.
- Uses available detections, frame descriptions, and security events to ground responses.
- Supports questions about detected objects, contextual activity, and incidents.
- Uses Google Gemini when configured.
- Provides a deterministic offline fallback when an API key or supported AI service is unavailable.

The analyst is designed to work with available application evidence rather than inventing unrecorded events.

### 7. Streamlit Application Interface

`src/dashboard/`

The application provides the following functional areas:

- **Dashboard:** Overview of analyzed sessions and security analytics.
- **Analyze Video:** Upload and process recorded surveillance footage.
- **Video Report:** Review overview, detected objects, timeline, and evidence.
- **Security Activity:** Inspect generated security incidents and alerts.
- **Search:** Retrieve frames using supported filters.
- **Facility Zones:** Configure monitoring zones and related security rules.
- **AI Security Analyst:** Investigate analyzed footage using natural-language questions.
- **Settings:** Configure supported application settings.

---

## Technology Stack

| Layer | Technology |
|---|---|
| Application UI | Python, Streamlit |
| Video Processing | OpenCV |
| Object Detection | Ultralytics YOLOv8 |
| Object Tracking | BoT-SORT, ByteTrack |
| Scene Understanding | Google Gemini Vision API |
| AI Security Analyst | Gemini API with deterministic offline fallback |
| Database | SQLite |
| Data Validation | Pydantic |
| Environment Configuration | python-dotenv |
| Testing | pytest |
| Version Control | Git and GitHub |

---

## Architecture Overview

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the detailed architecture, component responsibilities, and data flow.

### Processing Pipeline

```text
             Uploaded Video (.mp4)
                      |
                      v
          VideoIngestionService (OpenCV)
                      |
                      v
             Extracted Video Frames
                      |
                      v
          DetectionInferenceService
               (YOLOv8 + Tracker)
                      |
              +-------+-------+
              |               |
              v               v
       Object Detections   Annotated Frames
              |               |
              +-------+-------+
                      |
                      v
                SQLite Storage
                      |
             +--------+--------+
             |                 |
             v                 v
     EventGenerationService   FrameDescriptionService
     (Rules + Facility Zones)  (Gemini Vision)
             |                 |
             +--------+--------+
                      |
                      v
              Indexed Video Evidence
                      |
          +-----------+-----------+
          |           |           |
          v           v           v
       Analytics    Search    AI Security Analyst
          |           |           |
          +-----------+-----------+
                      |
                      v
                Streamlit UI
```

---

## Installation and Setup

### Prerequisites

- Python 3.10 or later (Python 3.12 was used during development).
- Git.
- A compatible environment for installing the Python dependencies.
- Google Gemini API key for live vision-language analysis and AI-assisted investigation.

### 1. Clone the Repository

```bash
git clone https://github.com/pranavrananaware/SkyGuard-AI.git
cd SkyGuard-AI
```

### 2. Create a Virtual Environment

**Windows PowerShell:**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file in the project root.

Use `.env.example` as a reference.

Example configuration:

```env
GOOGLE_API_KEY=your_gemini_api_key_here
LLM_PROVIDER=auto
VLM_PROVIDER=auto
VISION_MODEL_NAME=yolov8s.pt
ENABLE_OBJECT_TRACKING=true
TRACKER_CONFIG=botsort.yaml
DEFAULT_FRAME_INTERVAL_SEC=0.5
```

Replace the placeholder API key with your own key.

**Security note:** Never commit `.env` or expose API credentials in source code. The `.env` file is excluded through `.gitignore`.

Some AI-assisted functionality can use the available deterministic offline fallback when an API key is not configured. Live Gemini-based functionality requires a valid API key and supported model configuration.

### 5. YOLO Model Weights

YOLO model weights are downloaded or resolved by the Ultralytics model-loading workflow when required.

Model weight files (`*.pt`) are excluded from this repository to avoid committing large binary files.

---

## How to Run

Activate the virtual environment and start the Streamlit application:

```bash
streamlit run app.py --server.headless true --server.port 8501
```

Open the application in your browser:

```text
http://localhost:8501
```

---

## How to Test

Run the automated test suite:

```bash
python -m pytest tests/ -v --tb=short
```

**Latest reported test result: 114 tests passed.**

See [docs/TESTING.md](docs/TESTING.md) for testing details.

---

## Example Application Workflow

1. Open **Analyze Video** from the application sidebar.
2. Upload a recorded `.mp4` video.
3. Configure the frame sampling interval and tracking settings.
4. Start video analysis.
5. Open **Video Report** to inspect the results.

### Video Report Sections

- **Overview:** Session summary, analytics, and environment information.
- **Objects:** Object class breakdown and tracking histories.
- **Timeline:** Chronological scene information and consolidated security incidents.
- **Evidence:** Annotated frames with bounding boxes, confidence scores, tracking IDs, and available scene descriptions.

### Further Investigation

6. Open **Search** to filter available video frames by object class, confidence, or scene category.
7. Open **Security Activity** to inspect generated incidents.
8. Configure monitoring zones and security rules under **Facility Zones**.
9. Open **AI Security Analyst** to ask questions such as:
   - What security incidents were generated?
   - Which object classes were detected?
   - What environment is visible in the analyzed footage?

---

## Project Structure

```text
SkyGuard-AI/
│
├── app.py
├── requirements.txt
├── README.md
├── .gitignore
├── .env.example
│
├── .streamlit/
│   └── config.toml
│
├── src/
│   ├── agent/
│   ├── context/
│   ├── dashboard/
│   ├── database/
│   ├── events/
│   ├── indexing/
│   ├── video/
│   └── vision/
│
├── tests/
│
├── scripts/
│
├── docs/
│   ├── ARCHITECTURE.md
│   ├── TESTING.md
│   ├── LIMITATIONS.md
│   └── screenshots/
│
└── submission/
    ├── SkyGuard_AI_FlytBase_Final_Report_v1.2.pdf
    └── SkyGuard_AI_FlytBase_Final_Report_v1.2.md
```

The actual repository may contain additional supporting files and modules.

---

## Limitations and Assumptions

SkyGuard AI is an assignment prototype. Its current scope and limitations include:

- **Recorded video:** The current implementation analyzes uploaded or recorded video rather than connecting to a live drone feed.
- **Simulated telemetry:** Telemetry is simulated and is not verified physical GPS or drone telemetry.
- **Sampled-frame analysis:** Video processing and scene understanding operate according to configured sampling and processing settings.
- **Tracking limitations:** Tracking IDs are temporary associations and may change because of occlusion, camera movement, or association failures.
- **AI-generated descriptions:** Scene descriptions are model-generated estimates and may contain errors.
- **Analytical alerts:** Generated alerts indicate potentially relevant activity and do not independently establish a confirmed security breach.
- **No identity recognition:** The application does not identify real-world individuals.
- **External API dependency:** Gemini-based functionality depends on API availability, configuration, latency, and usage limits.

See [docs/LIMITATIONS.md](docs/LIMITATIONS.md) for additional details.

---

## Future Improvements

Potential future development areas include:

- Live drone video integration.
- Real drone telemetry and GPS integration.
- RTSP and MAVLink connectivity.
- Improved tracking under occlusion and camera movement.
- More advanced multi-camera and multi-session investigation.
- Additional configurable security rules.
- Scalable storage and processing for larger surveillance deployments.
- More extensive evaluation using labeled datasets and tracking ground truth.

These are future development opportunities, not claims about currently implemented functionality.

---

## Assignment Submission

**Project:** SkyGuard AI — Drone Security Analyst Agent

**Assignment:** FlytBase AI Engineer Assignment

**Developer:** Pranav Pradeep Rananaware

**GitHub Repository:** [SkyGuard AI](https://github.com/pranavrananaware/SkyGuard-AI)

The repository contains the application source code, automated tests, technical documentation, and final submission report.

The demonstration videos are linked in the [Project Resources](#project-resources) section above.

---

## License

This repository is maintained for the FlytBase AI Engineer assignment. No open-source license is granted unless a separate license file is added.
