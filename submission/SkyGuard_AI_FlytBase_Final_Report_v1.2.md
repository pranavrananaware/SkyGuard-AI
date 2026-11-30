# SkyGuard AI — Drone Security Analyst Agent
**FlytBase AI Engineer Assignment — Technical Implementation & Evaluation Report (v1.2)**

- **Candidate:** Pranav Pradeep Rananaware
- **Submission Date:** November 30, 2026
- **Version:** Version 1.2
- **Application Stack:** Python 3.12 · Streamlit · OpenCV · YOLOv8 · BoT-SORT · SQLite · Google Gemini (`gemini-3.5-flash-lite`)
- **Latest Verification:** `114 passed in 19.47s` (`python -m pytest tests/ -v --tb=short`) · 7 application pages (including Settings) verified with zero Streamlit exceptions.

---

## 2. Executive Summary
SkyGuard AI is a Drone Security Analyst Agent prototype that ingests recorded surveillance video, detects and tracks objects (`YOLOv8s` + `BoT-SORT`/`ByteTrack`), classifies sampled scenes (`gemini-3.5-flash-lite`), evaluates configurable security rules against Facility Zones, indexes every frame in SQLite, and assists operators via an evidence-grounded AI Security Analyst.

- **Key Limitations:** Uses **simulated drone telemetry** (`DeterministicTelemetrySimulator`), has **no live drone/GPS integration**, and treats all security alerts as **analytical indicators** requiring human review.

---

## 4. Requirements Traceability Matrix
All assignment requirements are mapped in `SkyGuard_AI_FlytBase_Final_Report_v1.2.pdf` Section 4 with strict statuses (`Implemented`, `Not Implemented`).

## 5–13. Architecture, Pipeline, Indexing, Custom Agent & Database
- **Navigation:** Seven application pages total, including Settings (`Dashboard`, `Analyze Video`, `Security Activity`, `Search`, `Facility Zones`, `AI Security Analyst`, `Settings`).
- **Custom Agent vs. LangChain:** Uses a lightweight custom evidence-grounded agent (`GroundedSecurityAnalystAgent`) for query parsing, SQLite evidence retrieval, prompt formatting, `gemini-3.5-flash-lite` generation (`maxOutputTokens=2048` + truncation notice), and deterministic `offline_fallback`.
- **Frame Indexing vs. VLM Coverage:** Frame indexing covers **all** extracted frames in SQLite; Gemini Vision scene descriptions are generated only for **sampled** frames (`vlm_sample_every_n=5`, `vlm_max_frames=10`; 4 frames per video in experiments).
- **After-Hours Rule:** Daytime operating hours are `06:00–20:00 UTC`; `AFTER_HOURS_PRESENCE` triggers **outside** `06:00–20:00 UTC` using analysis/simulated timestamps.

## 14–15. Testing, Experimental Results & Scalability
- **Automated Suite:** `114 passed in 19.47s`.
- **Dashboard vs. Section 15:** Dashboard totals (`8` videos, `107` unique tracked objects, `64` incidents) reflect all historical sessions in `data/skyguard.db`; Section 15 reports the 3 controlled experimental videos (`1` incident).
- **Detection-to-track association rate:** `(total_frame_detections - untracked_detections) / total_frame_detections * 100` (not a ground-truth tracking accuracy score).

## 18. Bonus Features and Additional Capabilities
- **Video Summarization:** `SQLitePatrolSummarizer` (`src/summarization/summarizer.py`) deterministically aggregates canonical object counts, incidents, and environment context.
- **Follow-up Question Answering:** `GroundedSecurityAnalystAgent` + Streamlit chat history supports multi-turn follow-up questions grounded in SQLite evidence.

## 20. Demonstration Videos & Voiceover
Three demonstration videos showcase the prototype's key capabilities, each with recorded voiceover narration synchronized to the actual application:

1. [Demo 01 – Video Processing, Object Detection & Tracking](https://drive.google.com/file/d/1RZQxf6V5N60tA-USwF3-JMjUWh_EnEwq/view?usp=sharing)
2. [Demo 02 – Contextual Analysis & AI Security Analyst](https://drive.google.com/file/d/1fcDXVQb4k-oeLL_ADiVuuXcC3XgUj1Xj/view?usp=sharing)
3. [Demo 03 – Search, Analytics & Architecture](https://drive.google.com/file/d/13xTdZ3RqWLJltWqtt5rwoJ2qYtYS9naS/view?usp=sharing)
