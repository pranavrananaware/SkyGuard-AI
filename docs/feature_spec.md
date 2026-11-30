# SkyGuard AI — Feature Specification

## 1. Product Value Proposition

Security teams operating autonomous or semi-autonomous patrol drones face information overload: continuous video feeds, raw telemetry streams, and isolated object detections are difficult to monitor in real time and time-consuming to audit after a shift.

**SkyGuard AI** transforms raw drone patrol streams into **actionable security intelligence** by:
1. Correlating visual detections with drone location, time, and zone rules.
2. Filtering noise into structured security events and prioritized alerts.
3. Indexing patrol frames so operators can search historical footage by natural language or metadata.
4. Providing an AI Security Analyst agent for grounded incident Q&A and automated shift summaries.

---

## 2. Target Users

- **Security Operations Center (SOC) Operators:** Monitor active patrols, triage alerts, and inspect flagged frames.
- **Site Security Managers:** Review shift summaries, recurring zone anomalies, and patrol coverage.

---

## 3. Functional Requirements (Across Phases)

### Phase 1 — Foundation & Dashboard Shell (Current)
- Modular Python package layout with typed `Protocol` interfaces for all 11 subsystems.
- Environment-driven configuration (`src/config.py`, `.env.example`).
- Runnable Streamlit dashboard shell displaying system status, module registry, and roadmap without mock/fake detections.

### Phase 2 — Ingestion, Vision & Persistence
- Simulated drone patrol telemetry (coordinates, altitude, speed, battery, heading).
- Video frame sampling at configurable FPS (`FRAME_SAMPLE_FPS`).
- Vision AI object detection returning labeled bounding boxes and confidence scores.
- SQLite persistence for patrols, telemetry, frames, and detections.

### Phase 3 — Context, Events & Alerting
- Zone and shift context awareness (e.g., restricted perimeter after hours).
- Event deduplication and lifecycle tracking (`open`, `acknowledged`, `resolved`).
- Configurable alert rules with severity levels (`low`, `medium`, `high`, `critical`).

### Phase 5 — Deterministic Security Event Engine (Current)
- Configurable, explainable rule evaluation (`PERSON_IN_RESTRICTED_ZONE`, `VEHICLE_IN_RESTRICTED_ZONE`, `AFTER_HOURS_PRESENCE`, `POSSIBLE_LOITERING`) without LLM guesswork.
- Cross-midnight operating schedule and timezone support (`zoneinfo.ZoneInfo`).
- Deterministic event IDs preventing duplicate events on repeated evaluation.
- Human-in-the-loop review workflow (`NEW`, `REVIEWING`, `CONFIRMED`, `DISMISSED`) in the **Security Events** dashboard.

---

## 4. Non-Functional Requirements

- **Traceability:** Every AI answer or alert must reference underlying event IDs, frame IDs, or telemetry timestamps.
- **Modularity:** Each subsystem must be testable in isolation via `pytest`.
- **Reproducibility:** Clean setup via `requirements.txt` and `.env.example`.
