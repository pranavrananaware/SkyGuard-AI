"""Generate D:\\SkyGuard AI\\submission\\SkyGuard_AI_FlytBase_Final_Report_v1.2.pdf."""

from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(r"D:\SkyGuard AI")
SHOTS = ROOT / "docs" / "screenshots"
OUT_DIR = ROOT / "submission"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_PDF = OUT_DIR / "SkyGuard_AI_FlytBase_Final_Report_v1.2.pdf"


def img_uri(name: str) -> str:
    return (SHOTS / name).resolve().as_uri()


HTML = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>SkyGuard AI — Technical Implementation & Evaluation Report (v1.2)</title>
<style>
  @page {{
    size: A4 portrait;
    margin: 20mm 16mm 20mm 16mm;
    @top-left {{ content: "SkyGuard AI — Drone Security Analyst Agent"; font-size: 8pt; color: #64748b; font-family: 'Segoe UI', Arial, sans-serif; }}
    @top-right {{ content: "FlytBase AI Engineer Assignment (v1.2)"; font-size: 8pt; color: #64748b; font-family: 'Segoe UI', Arial, sans-serif; }}
    @bottom-left {{ content: "Candidate: Pranav Pradeep Rananaware"; font-size: 8pt; color: #64748b; font-family: 'Segoe UI', Arial, sans-serif; }}
    @bottom-right {{ content: "Page " counter(page) " of " counter(pages); font-size: 8pt; color: #334155; font-weight: 600; font-family: 'Segoe UI', Arial, sans-serif; }}
  }}
  @page :first {{
    @top-left {{ content: none; }} @top-right {{ content: none; }}
    @bottom-left {{ content: none; }} @bottom-right {{ content: none; }}
  }}
  body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #1e293b; line-height: 1.46; font-size: 9.6pt; margin: 0; }}
  .cover {{ page-break-after: always; display: flex; flex-direction: column; justify-content: center; min-height: 245mm; border-left: 6px solid #1e3a8a; padding-left: 26px; }}
  .cover .badge {{ display: inline-block; background: #eff6ff; color: #1e3a8a; font-weight: 700; font-size: 8.5pt; letter-spacing: 0.6px; padding: 5px 12px; border-radius: 4px; margin-bottom: 16px; width: fit-content; }}
  .cover h1 {{ font-size: 30pt; color: #0f172a; margin: 0 0 8px 0; }}
  .cover .subtitle {{ font-size: 14pt; color: #334155; font-weight: 600; margin: 0 0 10px 0; }}
  .cover .desc {{ font-size: 10.2pt; color: #475569; margin: 0 0 26px 0; max-width: 520px; }}
  .cover .meta-table {{ width: 88%; border-collapse: collapse; margin-top: 10px; }}
  .cover .meta-table td {{ border: 1px solid #e2e8f0; padding: 7px 10px; font-size: 9.4pt; }}
  .cover .meta-table td:first-child {{ background: #f8fafc; font-weight: 600; width: 34%; color: #0f172a; }}
  h2 {{ color: #0f172a; font-size: 13pt; border-bottom: 2px solid #1e3a8a; padding-bottom: 4px; margin-top: 16px; margin-bottom: 8px; page-break-after: avoid; }}
  h3 {{ color: #1e3a8a; font-size: 10.5pt; margin-top: 10px; margin-bottom: 5px; page-break-after: avoid; }}
  p {{ margin: 0 0 7px 0; }}
  ul, ol {{ margin: 4px 0 9px 0; padding-left: 20px; }}
  li {{ margin-bottom: 3px; }}
  table {{ width: 100%; border-collapse: collapse; margin: 8px 0 12px 0; font-size: 8.4pt; page-break-inside: auto; }}
  tr {{ page-break-inside: avoid; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 5px 6px; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; color: #0f172a; font-weight: 600; }}
  .toc-table td {{ border: none; border-bottom: 1px dotted #cbd5e1; padding: 3.5px 6px; }}
  .diagram-box {{ background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; padding: 10px; margin: 10px 0 12px 0; text-align: center; page-break-inside: avoid; }}
  .figure {{ margin: 9px 0 13px 0; page-break-inside: avoid; }}
  .figure img {{ width: 100%; height: auto; border: 1px solid #cbd5e1; border-radius: 4px; }}
  .caption {{ font-size: 8.2pt; color: #475569; margin-top: 4px; text-align: center; font-style: italic; }}
  .callout {{ background: #f8fafc; border-left: 4px solid #1e3a8a; padding: 8px 12px; margin: 8px 0 12px 0; font-size: 9pt; page-break-inside: avoid; }}
  .status-imp {{ color: #15803d; font-weight: 600; }}
  .status-not {{ color: #b91c1c; font-weight: 600; }}
  .status-pend {{ color: #1d4ed8; font-weight: 600; }}
  .page-break {{ page-break-before: always; }}
  code {{ background: #f1f5f9; padding: 1px 4px; border-radius: 3px; font-size: 8.4pt; font-family: Consolas, monospace; }}
</style>
</head>
<body>

<!-- 1. COVER PAGE -->
<div class="cover">
  <div class="badge">FLYTBASE AI ENGINEER ASSIGNMENT</div>
  <h1>SkyGuard AI</h1>
  <div class="subtitle">Drone Security Analyst Agent</div>
  <div class="desc">Technical Implementation and Evaluation Report — Automated Surveillance Video Analysis, Multi-Frame Object Tracking, Scene Understanding, Frame-by-Frame Indexing, and Evidence-Grounded AI Security Analysis.</div>
  <table class="meta-table">
    <tr><td>Candidate</td><td>Pranav Pradeep Rananaware</td></tr>
    <tr><td>Submission Date</td><td>November 30, 2026</td></tr>
    <tr><td>Report Version</td><td>Version 1.2</td></tr>
    <tr><td>Application Stack</td><td>Python 3.12 · Streamlit · OpenCV · YOLOv8 · BoT-SORT · SQLite · Google Gemini</td></tr>
    <tr><td>Verification</td><td>114/114 pytest tests passed (19.47s) · 7 application pages (including Settings) verified</td></tr>
  </table>
</div>

<!-- TABLE OF CONTENTS -->
<h2>Table of Contents</h2>
<table class="toc-table">
  <tr><td><strong>Section 1</strong></td><td>Cover Page</td></tr>
  <tr><td><strong>Section 2</strong></td><td>Executive Summary</td></tr>
  <tr><td><strong>Section 3</strong></td><td>Problem Statement and Feature Specification</td></tr>
  <tr><td><strong>Section 4</strong></td><td>Requirements Traceability Matrix</td></tr>
  <tr><td><strong>Section 5</strong></td><td>System Architecture</td></tr>
  <tr><td><strong>Section 6</strong></td><td>Technology Stack and Design Decisions</td></tr>
  <tr><td><strong>Section 7</strong></td><td>Video Ingestion and Processing</td></tr>
  <tr><td><strong>Section 8</strong></td><td>Object Detection and Tracking</td></tr>
  <tr><td><strong>Section 9</strong></td><td>Scene Understanding and Context</td></tr>
  <tr><td><strong>Section 10</strong></td><td>Security Event Detection and Alerts</td></tr>
  <tr><td><strong>Section 11</strong></td><td>Frame-by-Frame Indexing and Search</td></tr>
  <tr><td><strong>Section 12</strong></td><td>AI Security Analyst — Agent Design and Evidence Grounding</td></tr>
  <tr><td><strong>Section 13</strong></td><td>Database Design and Data Model</td></tr>
  <tr><td><strong>Section 14</strong></td><td>Testing and Quality Assurance</td></tr>
  <tr><td><strong>Section 15</strong></td><td>Experimental Results and Scalability</td></tr>
  <tr><td><strong>Section 16</strong></td><td>AI-Assisted Development Workflow</td></tr>
  <tr><td><strong>Section 17</strong></td><td>Assumptions and Limitations</td></tr>
  <tr><td><strong>Section 18</strong></td><td>Bonus Features and Additional Capabilities</td></tr>
  <tr><td><strong>Section 19</strong></td><td>Future Improvements</td></tr>
  <tr><td><strong>Section 20</strong></td><td>Demonstration Videos</td></tr>
  <tr><td><strong>Section 21</strong></td><td>Conclusion and References</td></tr>
</table>

<div class="page-break"></div>

<!-- 2. EXECUTIVE SUMMARY -->
<h2>2. Executive Summary</h2>
<p>
  <strong>SkyGuard AI</strong> is a Python and Streamlit prototype of a Drone Security Analyst Agent designed to analyze recorded aerial and facility surveillance video, detect and track objects across frames, classify visual environments, evaluate configurable security rules, index every extracted frame in SQLite, and assist operators through an evidence-grounded AI Security Analyst.
</p>
<ul>
  <li><strong>Implemented Capabilities:</strong> OpenCV video ingestion with SHA-256 deduplication; YOLOv8s detection + BoT-SORT/ByteTrack session-scoped tracking; Gemini Vision (<code>gemini-3.5-flash-lite</code>) 15-category scene classification; configurable Facility Zones and consolidated security rules; 8-table SQLite persistence with multi-filter frame search; and a <strong>7-page Streamlit application (including Settings)</strong> with a custom AI Security Analyst and deterministic offline fallback.</li>
  <li><strong>Testing Outcomes:</strong> <code>114</code> automated <code>pytest</code> tests passed in <code>19.47s</code>; all <code>7</code> application pages were browser-verified at <code>http://localhost:8501</code> with zero Streamlit exceptions.</li>
  <li><strong>Key Limitations:</strong> Telemetry is <strong>simulated</strong> (<code>DeterministicTelemetrySimulator</code>); there is <strong>no live drone or real GPS integration</strong>; track IDs are temporary within-session associations rather than physical identities; and security alerts are analytical indicators requiring human review.</li>
</ul>

<!-- 3. PROBLEM STATEMENT AND FEATURE SPECIFICATION -->
<h2>3. Problem Statement and Feature Specification</h2>
<p>
  Security teams monitoring large facilities need to turn raw aerial video into actionable, searchable evidence. SkyGuard AI delivers: (1) automated surveillance analysis, (2) contextual event detection, (3) historical video investigation, (4) searchable security evidence, and (5) AI-assisted security analysis.
</p>
<ol>
  <li><strong>FR-1 — Video &amp; Simulated Telemetry Ingestion:</strong> Extract frames at configurable intervals (<code>0.5s</code> default), compute SHA-256 hashes, and pair frames with deterministic simulated telemetry.</li>
  <li><strong>FR-2 — Detection, Tracking &amp; Scene Context:</strong> Run YOLOv8s detection, associate objects via BoT-SORT/ByteTrack, separate total detections from unique tracked objects and untracked detections, and classify sampled scenes via Gemini Vision.</li>
  <li><strong>FR-3 — Indexing, Rules &amp; Grounded AI Analyst:</strong> Index all extracted frames in SQLite, evaluate security rules against Facility Zones, and answer operator questions strictly from stored SQLite evidence.</li>
</ol>

<div class="page-break"></div>

<!-- 4. REQUIREMENTS TRACEABILITY MATRIX -->
<h2>4. Requirements Traceability Matrix</h2>
<table>
  <tr>
    <th style="width:19%">Assignment Requirement</th>
    <th style="width:31%">Implementation</th>
    <th style="width:18%">Evidence</th>
    <th style="width:12%">Status</th>
    <th style="width:20%">Limitation / Notes</th>
  </tr>
  <tr><td>Simulated telemetry</td><td><code>DeterministicTelemetrySimulator</code> generates lat/lon, altitude, speed, heading, battery, zone</td><td><code>src/telemetry/simulator.py</code></td><td class="status-imp">Implemented</td><td>Simulated only; not real drone GPS</td></tr>
  <tr><td>Video processing</td><td><code>OpenCVVideoProcessor</code> + <code>VideoIngestionService</code> extracts <code>.jpg</code> frames</td><td><code>src/video/processor.py</code></td><td class="status-imp">Implemented</td><td>Recorded files only; no live stream</td></tr>
  <tr><td>Live drone connectivity</td><td>None</td><td>N/A</td><td class="status-not">Not Implemented</td><td>Prototype operates on uploaded videos</td></tr>
  <tr><td>Object detection &amp; tracking</td><td><code>YOLODetector</code> (<code>yolov8s.pt</code>) + <code>YOLOObjectTracker</code> (<code>botsort.yaml</code>)</td><td><code>src/vision/</code></td><td class="status-imp">Implemented</td><td>Session-scoped IDs, not physical identity</td></tr>
  <tr><td>Security alerts &amp; rules</td><td>Restricted zone, after-hours (outside <code>06:00–20:00 UTC</code>), loitering + consolidation</td><td><code>src/events/rules.py</code></td><td class="status-imp">Implemented</td><td>Analytical indicators, not confirmed breaches</td></tr>
  <tr><td>Frame-by-frame indexing &amp; search</td><td>SQLite <code>frames</code>, <code>detections</code>, <code>frame_descriptions</code> + <code>SQLiteFrameSearchService</code></td><td><code>src/indexing/search.py</code></td><td class="status-imp">Implemented</td><td>Keyword, class, conf, zone, session, scene</td></tr>
  <tr><td>AI-generated component</td><td><code>GeminiVLMProvider</code> + <code>GroundedSecurityAnalystAgent</code> (<code>gemini-3.5-flash-lite</code>)</td><td><code>src/vision/vlm.py</code>, <code>src/agent/analyst.py</code></td><td class="status-imp">Implemented</td><td>Includes deterministic <code>offline_fallback</code></td></tr>
  <tr><td>Feature spec, Architecture, QA &amp; Docs</td><td><code>README.md</code>, <code>docs/ARCHITECTURE.md</code>, <code>TESTING.md</code>, <code>LIMITATIONS.md</code>, 114 pytest tests</td><td><code>docs/</code>, <code>tests/</code></td><td class="status-imp">Implemented</td><td>114 passed in 19.47s; 7-page UI verified</td></tr>
  <tr><td>AI tool usage</td><td>Documented in Section 16</td><td>Section 16</td><td class="status-imp">Implemented</td><td>Gemini + Antigravity coding assistant</td></tr>
  <tr><td>Bonus: Summarization &amp; Follow-ups</td><td><code>SQLitePatrolSummarizer</code> + multi-turn Streamlit chat</td><td>Section 18</td><td class="status-imp">Implemented</td><td>Deterministic summary; session chat</td></tr>
  <tr><td>Demonstration videos &amp; voiceover</td><td>3 narrated videos uploaded to Google Drive (Section 20)</td><td>Section 20</td><td class="status-imp">Implemented</td><td>Clickable Drive links in Section 20</td></tr>
</table>

<!-- 5. SYSTEM ARCHITECTURE -->
<h2>5. System Architecture</h2>
<p>
  Ingestion, YOLOv8 detection/tracking, and rule evaluation run <strong>synchronously</strong> per analysis; telemetry is <strong>simulated</strong>; and Gemini Vision/LLM calls are <strong>externally API-dependent</strong> with deterministic offline fallbacks.
</p>
<div class="diagram-box">
  <svg viewBox="0 0 760 195" width="100%" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Arial, sans-serif" font-size="10.5">
    <rect x="10" y="70" width="118" height="52" rx="6" fill="#eff6ff" stroke="#1e3a8a"/>
    <text x="69" y="91" text-anchor="middle" font-weight="600" fill="#0f172a">Video Ingestion</text>
    <text x="69" y="107" text-anchor="middle" font-size="9" fill="#475569">OpenCV + Sim Tel</text>
    <line x1="128" y1="96" x2="155" y2="96" stroke="#64748b" stroke-width="1.5"/>
    <rect x="155" y="70" width="132" height="52" rx="6" fill="#f0fdf4" stroke="#15803d"/>
    <text x="221" y="91" text-anchor="middle" font-weight="600" fill="#14532d">YOLOv8 + BoT-SORT</text>
    <text x="221" y="107" text-anchor="middle" font-size="9" fill="#475569">Detect &amp; Track IDs</text>
    <line x1="287" y1="96" x2="314" y2="96" stroke="#64748b" stroke-width="1.5"/>
    <rect x="314" y="70" width="122" height="52" rx="6" fill="#fefce8" stroke="#ca8a04"/>
    <text x="375" y="91" text-anchor="middle" font-weight="600" fill="#713f12">SQLite DB</text>
    <text x="375" y="107" text-anchor="middle" font-size="9" fill="#475569">8 Tables (skyguard.db)</text>
    <line x1="436" y1="96" x2="464" y2="48" stroke="#64748b" stroke-width="1.5"/>
    <line x1="436" y1="96" x2="464" y2="144" stroke="#64748b" stroke-width="1.5"/>
    <rect x="464" y="22" width="138" height="52" rx="6" fill="#faf5ff" stroke="#7e22ce"/>
    <text x="533" y="43" text-anchor="middle" font-weight="600" fill="#581c87">Gemini Vision</text>
    <text x="533" y="59" text-anchor="middle" font-size="9" fill="#475569">Sampled Frames</text>
    <rect x="464" y="118" width="138" height="52" rx="6" fill="#fef2f2" stroke="#b91c1c"/>
    <text x="533" y="139" text-anchor="middle" font-weight="600" fill="#7f1d1d">Security Rules</text>
    <text x="533" y="155" text-anchor="middle" font-size="9" fill="#475569">Zones &amp; Consolidation</text>
    <line x1="602" y1="48" x2="628" y2="96" stroke="#64748b" stroke-width="1.5"/>
    <line x1="602" y1="144" x2="628" y2="96" stroke="#64748b" stroke-width="1.5"/>
    <rect x="628" y="70" width="122" height="52" rx="6" fill="#eff6ff" stroke="#1e3a8a"/>
    <text x="689" y="91" text-anchor="middle" font-weight="600" fill="#0f172a">Streamlit UI</text>
    <text x="689" y="107" text-anchor="middle" font-size="9" fill="#475569">7 Pages (incl. Settings)</text>
  </svg>
</div>

<!-- 6. TECHNOLOGY STACK AND DESIGN DECISIONS -->
<h2>6. Technology Stack and Design Decisions</h2>
<table>
  <tr><th>Technology</th><th>Role</th><th>Why Selected</th><th>Actual Implementation</th></tr>
  <tr><td>Python 3.12 + Streamlit (<code>&gt;=1.39.0</code>)</td><td>Web UI</td><td>Rapid 7-page SaaS UI without separate frontend build</td><td><code>app.py</code>, <code>src/dashboard/</code></td></tr>
  <tr><td>OpenCV (<code>&gt;=4.10.0</code>)</td><td>Video Processing</td><td>Frame extraction &amp; metadata inspection</td><td><code>src/video/processor.py</code> (<code>0.5s</code> default)</td></tr>
  <tr><td>Ultralytics YOLOv8 (<code>&gt;=8.3.0</code>)</td><td>Object Detection</td><td>Fast COCO detection with native tracker hooks</td><td><code>yolov8s.pt</code>, <code>conf=0.50</code>, <code>iou=0.50</code>, <code>imgsz=800</code></td></tr>
  <tr><td>BoT-SORT / ByteTrack</td><td>Tracking</td><td>Ultralytics-integrated multi-frame association</td><td><code>botsort.yaml</code> (default), session-scoped IDs</td></tr>
  <tr><td>Google Gemini (<code>gemini-3.5-flash-lite</code>)</td><td>VLM &amp; Analyst</td><td>Structured JSON scene output + grounded Q&amp;A</td><td><code>src/vision/vlm.py</code>, <code>src/agent/analyst.py</code></td></tr>
  <tr><td>SQLite (<code>data/skyguard.db</code>)</td><td>Persistence</td><td>Zero-config relational DB with FKs &amp; indexes</td><td><code>src/database/schema.py</code> (8 tables)</td></tr>
</table>
<div class="callout">
  <strong>BoT-SORT vs. ByteTrack:</strong> BoT-SORT was selected as the default tracker because it is available through the Ultralytics tracking pipeline and supports camera-motion compensation configurations. ByteTrack is also available as an alternative. This prototype did not perform a controlled benchmark comparing the two trackers on the same aerial dataset; therefore, no comparative accuracy claim is made.
</div>

<div class="page-break"></div>

<!-- 7. VIDEO INGESTION AND PROCESSING -->
<h2>7. Video Ingestion and Processing</h2>
<p>
  On <strong>Analyze Video</strong>, <code>OpenCVVideoProcessor</code> validates file size (<code>max_video_size_mb=200</code>), extracts metadata, computes a SHA-256 hash for deterministic <code>session_id</code>s, samples frames at <code>0.5s</code> (default, up to <code>300</code> frames), and pairs them with simulated telemetry (default <code>route_id="unmapped"</code>).
</p>
<div class="figure">
  <img src="{img_uri('analyze_video.png')}" alt="Analyze Video">
  <div class="caption">Figure 1: Analyze Video page — upload interface, sampling/tracker settings, and session selector.</div>
</div>
<div class="figure">
  <img src="{img_uri('video_report.png')}" alt="Video Report Overview">
  <div class="caption">Figure 2: Video Report (Overview) — canonical metrics for 3622523-uhd_2562_1440_30fps.mp4 (13 unique tracked objects, 113 detections, 16 untracked detections, 100% Gate / Checkpoint).</div>
</div>

<div class="page-break"></div>

<!-- 8. OBJECT DETECTION AND TRACKING -->
<h2>8. Object Detection and Tracking</h2>
<p>
  <code>DetectionInferenceService</code> separates: (1) <strong>Total Frame Detections</strong> (all bounding-box observations), (2) <strong>Unique Tracked Objects</strong> (distinct session-scoped <code>track_id</code>s, each assigned to its dominant class), and (3) <strong>Untracked Detections</strong> (preserved separately when <code>track_id</code> is <code>None</code>). Track IDs represent temporary within-session associations and do not establish permanent real-world identities.
</p>
<div class="figure">
  <img src="{img_uri('video_report_objects.png')}" alt="Objects Tab">
  <div class="caption">Figure 3: Video Report (Objects Tab) — per-class breakdown for 3622523-uhd_2562_1440_30fps.mp4 (13 unique tracked objects, 113 total detections, 16 untracked).</div>
</div>
<div class="figure">
  <img src="{img_uri('tracking_container_yard.jpg')}" alt="Container Yard Tracking">
  <div class="caption">Figure 4: Annotated evidence frames from 6585382-uhd_2560_1440_30fps.mp4 showing persistent Truck #1 and Person #7/#10 track IDs.</div>
</div>
<div class="figure">
  <img src="{img_uri('tracking_roadway.jpg')}" alt="Roadway Tracking">
  <div class="caption">Figure 5: Annotated evidence frames showing Car #1 tracked across sampled roadway frames with within-session association disclaimer.</div>
</div>

<div class="page-break"></div>

<!-- 9. SCENE UNDERSTANDING AND CONTEXT -->
<h2>9. Scene Understanding and Context</h2>
<p>
  <strong>Frame indexing covers all extracted frames.</strong> Gemini Vision (<code>gemini-3.5-flash-lite</code>) scene descriptions are generated only for <strong>selected sampled frames</strong> (<code>vlm_sample_every_n=5</code>, <code>vlm_max_frames=10</code>; 4 frames per video in experiments) and are not available for every indexed frame. Scene classifications are model estimates and can be incorrect.
</p>
<div class="figure">
  <img src="{img_uri('video_report_timeline.png')}" alt="Timeline Tab">
  <div class="caption">Figure 6: Video Report (Timeline Tab) — chronological AI scene classification entries for sampled frames.</div>
</div>
<div class="figure">
  <img src="{img_uri('video_report_evidence.png')}" alt="Evidence Tab">
  <div class="caption">Figure 7: Video Report (Evidence Tab) — annotated frames with bounding boxes, track IDs, and AI scene captions.</div>
</div>

<div class="page-break"></div>

<!-- 10. SECURITY EVENT DETECTION AND ALERTS -->
<h2>10. Security Event Detection and Alerts</h2>
<p>
  <code>RuleEvaluationService</code> (<code>src/events/rules.py</code>) evaluates four predefined rules: <code>PERSON_IN_RESTRICTED_ZONE</code>, <code>VEHICLE_IN_RESTRICTED_ZONE</code>, <code>AFTER_HOURS_PRESENCE</code>, and <code>POSSIBLE_LOITERING</code>. Daytime operating hours are configured as <code>06:00–20:00 UTC</code>; therefore, <code>AFTER_HOURS_PRESENCE</code> triggers <strong>outside</strong> <code>06:00–20:00 UTC</code>. Timestamp-based rules currently use the application's simulated/generated analysis timestamps and do not establish original real-world recording time. Alerts are analytical indicators requiring human review.
</p>
<div class="figure">
  <img src="{img_uri('security_activity.png')}" alt="Security Activity">
  <div class="caption">Figure 8: Security Activity — consolidated incident cards across historical sessions in data/skyguard.db.</div>
</div>
<div class="figure">
  <img src="{img_uri('facility_zones.png')}" alt="Facility Zones">
  <div class="caption">Figure 9: Facility Zones — 7 configured zones (7 enabled, 5 High/Critical).</div>
</div>

<div class="page-break"></div>

<!-- 11. FRAME-BY-FRAME INDEXING AND SEARCH -->
<h2>11. Frame-by-Frame Indexing and Search</h2>
<p>
  Every extracted frame is indexed in SQLite (<code>frames</code>, <code>detections</code>, <code>frame_descriptions</code>) with timestamps, session IDs, zone labels, object classes, confidence scores, track IDs, and AI scene categories. <code>SQLiteFrameSearchService</code> joins these tables using indexed columns so operators can query historical footage by object, keyword, confidence, zone, or scene.
</p>
<div class="figure">
  <img src="{img_uri('search.png')}" alt="Search Page">
  <div class="caption">Figure 10: Search page — filtered by Person with scoped KPIs: Unique Objects (This Page), Matching Frames (Total), and Detections (This Page).</div>
</div>
<div class="callout">
  <strong>Assignment Example Scenarios:</strong> The detector identifies generic COCO vehicle classes (e.g., <code>car</code>, <code>truck</code>, <code>bus</code>) rather than specific make/model/color (e.g., "blue Ford F150"). An illustrative expected output for a specific vehicle query would return matching <code>truck</code>/<code>car</code> frames with timestamps and track IDs, rather than verified make/model identity.
</div>

<div class="page-break"></div>

<!-- 12. AI SECURITY ANALYST -->
<h2>12. AI Security Analyst — Agent Design and Evidence Grounding</h2>
<div class="callout">
  <strong>Custom Agent vs. LangChain:</strong> SkyGuard AI uses a lightweight custom evidence-grounded agent architecture rather than LangChain. The prototype has a defined workflow for query parsing, SQLite evidence retrieval, evidence formatting, model response generation (<code>gemini-3.5-flash-lite</code>, <code>maxOutputTokens=2048</code> with explicit truncation notice), and deterministic <code>offline_fallback</code>. This reduced framework overhead, simplified debugging, and allowed direct control over evidence grounding.
</div>
<div class="figure">
  <img src="{img_uri('ai_analyst.png')}" alt="AI Security Analyst">
  <div class="caption">Figure 11: AI Security Analyst — evidence-grounded response to "What security incidents occurred?" with simulated telemetry disclaimers and truncation notice.</div>
</div>

<div class="page-break"></div>

<!-- 13. DATABASE DESIGN AND DATA MODEL -->
<h2>13. Database Design and Data Model</h2>
<p>
  <code>src/database/schema.py</code> defines 8 SQLite tables with foreign-key constraints and 16 indexes: <code>monitoring_sessions</code>, <code>telemetry</code>, <code>frames</code>, <code>detections</code>, <code>security_events</code>, <code>facility_zones</code>, <code>frame_descriptions</code>, and <code>alerts</code>.
</p>
<div class="diagram-box">
  <svg viewBox="0 0 760 180" width="100%" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Arial, sans-serif" font-size="9.5">
    <rect x="15" y="62" width="145" height="55" rx="5" fill="#eff6ff" stroke="#1e3a8a"/>
    <text x="87" y="82" text-anchor="middle" font-weight="700">monitoring_sessions</text>
    <text x="87" y="98" text-anchor="middle" fill="#475569">PK: session_id</text>
    <line x1="160" y1="89" x2="210" y2="89" stroke="#475569" stroke-width="1.3"/>
    <rect x="210" y="62" width="135" height="55" rx="5" fill="#f0fdf4" stroke="#15803d"/>
    <text x="277" y="82" text-anchor="middle" font-weight="700">frames</text>
    <text x="277" y="98" text-anchor="middle" fill="#475569">PK: frame_id | FK: session_id</text>
    <line x1="345" y1="77" x2="410" y2="35" stroke="#475569" stroke-width="1.3"/>
    <line x1="345" y1="89" x2="410" y2="89" stroke="#475569" stroke-width="1.3"/>
    <line x1="345" y1="102" x2="410" y2="145" stroke="#475569" stroke-width="1.3"/>
    <rect x="410" y="10" width="155" height="44" rx="5" fill="#fefce8" stroke="#ca8a04"/>
    <text x="487" y="29" text-anchor="middle" font-weight="700">detections</text>
    <text x="487" y="44" text-anchor="middle" fill="#475569">PK: detection_id | track_id</text>
    <rect x="410" y="67" width="155" height="44" rx="5" fill="#faf5ff" stroke="#7e22ce"/>
    <text x="487" y="86" text-anchor="middle" font-weight="700">frame_descriptions</text>
    <text x="487" y="101" text-anchor="middle" fill="#475569">PK: frame_id | scene_category</text>
    <rect x="410" y="125" width="155" height="44" rx="5" fill="#fef2f2" stroke="#b91c1c"/>
    <text x="487" y="144" text-anchor="middle" font-weight="700">security_events</text>
    <text x="487" y="159" text-anchor="middle" fill="#475569">PK: event_id | severity, zone</text>
    <line x1="565" y1="147" x2="605" y2="147" stroke="#475569" stroke-width="1.3"/>
    <rect x="605" y="125" width="140" height="44" rx="5" fill="#f1f5f9" stroke="#475569"/>
    <text x="675" y="144" text-anchor="middle" font-weight="700">alerts / facility_zones</text>
    <text x="675" y="159" text-anchor="middle" fill="#475569">FK: event_id / zone_id</text>
  </svg>
</div>

<!-- 14. TESTING AND QUALITY ASSURANCE -->
<h2>14. Testing and Quality Assurance</h2>
<p>
  <strong>Automated Suite:</strong> <code>114 passed in 19.47s</code> (<code>python -m pytest tests/ -v --tb=short</code>). <strong>Browser Verification:</strong> All 7 application pages (including Settings) verified at <code>http://localhost:8501</code> with zero Streamlit exceptions.
</p>
<table>
  <tr><th>Test Case</th><th>Scenario</th><th>Expected Result</th><th>Status</th></tr>
  <tr><td><code>test_restricted_zone_person_and_vehicle_rules</code></td><td>Person/vehicle in restricted zone</td><td>Triggers <code>PERSON/VEHICLE_IN_RESTRICTED_ZONE</code></td><td class="status-imp">PASSED</td></tr>
  <tr><td><code>test_after_hours_and_cross_midnight_schedules</code></td><td>Cross-midnight schedule evaluation</td><td>Triggers <code>AFTER_HOURS_PRESENCE</code> outside hours</td><td class="status-imp">PASSED</td></tr>
  <tr><td><code>test_loitering_rule_and_no_identity_claim</code></td><td>Repeated presence across frames</td><td>Triggers <code>POSSIBLE_LOITERING</code> without identity claim</td><td class="status-imp">PASSED</td></tr>
  <tr><td><code>test_unmapped_route_never_triggers_fake_restricted_zone</code></td><td>Unmapped route</td><td>0 fake restricted-zone breaches</td><td class="status-imp">PASSED</td></tr>
  <tr><td><code>test_session_scoped_tracks_and_untracked_and_dynamic_classes_survive_restart</code></td><td>Cross-session track IDs + offline analyst</td><td>2 unique trucks, <code>offline_fallback</code></td><td class="status-imp">PASSED</td></tr>
  <tr><td><code>test_consistent_counts_and_track_class_consistency</code></td><td>Mixed classes + flickering track</td><td>Overview, KPIs &amp; Objects agree</td><td class="status-imp">PASSED</td></tr>
  <tr><td><code>test_gemini_llm_truncation_notice</code></td><td><code>finishReason == "MAX_TOKENS"</code></td><td>Appends explicit truncation notice</td><td class="status-imp">PASSED</td></tr>
</table>
<div class="figure">
  <img src="{img_uri('settings.png')}" alt="Settings Page">
  <div class="caption">Figure 12: Settings page — configuration summary and database maintenance controls.</div>
</div>

<div class="page-break"></div>

<!-- 15. EXPERIMENTAL RESULTS AND SCALABILITY -->
<h2>15. Experimental Results and Scalability</h2>
<div class="callout">
  <strong>Dashboard vs. Experimental Subset:</strong> Dashboard metrics (<code>8</code> videos, <code>107</code> unique tracked objects, <code>64</code> incidents) represent all historical sessions currently stored in <code>data/skyguard.db</code>. This section presents three selected videos used for controlled experimental evaluation (<code>1</code> incident total).
</div>
<p><strong>Detection-to-track association rate</strong> is defined as <code>(total_frame_detections - untracked_detections) / total_frame_detections * 100</code>. It is not a ground-truth tracking accuracy, precision, or recall score.</p>
<table>
  <tr>
    <th>Metric</th>
    <th>17450865_3840_2160_50fps.mp4<br>(Urban / People)</th>
    <th>6585382-uhd_2560_1440_30fps.mp4<br>(Container Yard)</th>
    <th>3622523-uhd_2562_1440_30fps.mp4<br>(Gate / Mixed)</th>
  </tr>
  <tr><td>Duration / Res / FPS</td><td>15.1s · 3840x2160 · 50fps</td><td>23.0s · 2560x1440 · 30fps</td><td>19.3s · 2562x1440 · 30fps</td></tr>
  <tr><td>Sampled Frames</td><td>31 (0.5s interval)</td><td>23 (1.0s interval)</td><td>39 (0.5s interval)</td></tr>
  <tr><td>Ingest / YOLO / VLM Time</td><td>34.0s / 21.5s / 15.8s</td><td>9.6s / 8.1s / 11.3s</td><td>14.1s / 12.8s / 11.6s</td></tr>
  <tr><td>Total Detections</td><td>186 (181 security, 5 other)</td><td>117</td><td>113</td></tr>
  <tr><td>Unique Tracked Objects</td><td>20</td><td>18</td><td>13</td></tr>
  <tr><td>Untracked Detections</td><td>45</td><td>43</td><td>16</td></tr>
  <tr><td>Detection-to-Track Assoc. Rate</td><td>75.8%</td><td>63.2%</td><td>85.8%</td></tr>
  <tr><td>Security Incidents</td><td>0</td><td>1 (MEDIUM, Possible Loitering)</td><td>0</td></tr>
  <tr><td>Dominant AI Scene (4 VLM frames)</td><td>Road / Roadway (100%)</td><td>Loading/Unloading (75%), Industrial (25%)</td><td>Gate / Checkpoint (100%)</td></tr>
</table>
<p><strong>Scalability:</strong> No formal enterprise load test was performed. Frame sampling reduces CPU/YOLO load, VLM calls add ~11–16s latency per 4 frames, and SQLite suits a single-node prototype; production scaling requires async workers and distributed storage.</p>
<div class="figure">
  <img src="{img_uri('dashboard.png')}" alt="Dashboard">
  <div class="caption">Figure 13: Dashboard — historical session totals across all 8 stored sessions in data/skyguard.db.</div>
</div>

<!-- 16. AI-ASSISTED DEVELOPMENT WORKFLOW -->
<h2>16. AI-Assisted Development Workflow</h2>
<table>
  <tr><th>AI Tool</th><th>What It Was Used For</th><th>Generated / Assisted</th><th>Candidate Validation and Modification</th></tr>
  <tr><td>Google Gemini (<code>gemini-3.5-flash-lite</code>)</td><td>In-app VLM &amp; AI Analyst</td><td>Scene JSON &amp; grounded Q&amp;A</td><td>Prompt tuning, JSON fallback, truncation notice</td></tr>
  <tr><td>Antigravity AI Coding Assistant</td><td>Architecture, code, tests, docs</td><td>Modular services, bug fixes, 114 pytest tests, Playwright screenshots, PDF</td><td>Reviewed diffs, ran 114 tests, verified 7-page UI</td></tr>
</table>

<!-- 17. ASSUMPTIONS AND LIMITATIONS -->
<h2>17. Assumptions and Limitations</h2>
<ul>
  <li><strong>Simulated Telemetry &amp; No Live Drone:</strong> Uses <code>DeterministicTelemetrySimulator</code> on recorded files; no real GPS or live drone stream.</li>
  <li><strong>No Physical Identity Recognition:</strong> Track IDs are temporary within-session associations.</li>
  <li><strong>Analytical Indicators Only:</strong> Security alerts do not confirm real-world breaches.</li>
  <li><strong>Model &amp; API Dependencies:</strong> YOLOv8 false positives/negatives; tracking degrades under fast motion; live VLM/LLM requires Gemini API quota.</li>
</ul>

<!-- 18. BONUS FEATURES AND ADDITIONAL CAPABILITIES -->
<h2>18. Bonus Features and Additional Capabilities</h2>
<ul>
  <li><strong>Video Summarization:</strong> <code>SQLitePatrolSummarizer</code> (<code>src/summarization/summarizer.py</code>) deterministically aggregates canonical object counts, incidents, and environment context into structured summaries.</li>
  <li><strong>Follow-up Question Answering:</strong> <code>GroundedSecurityAnalystAgent</code> + Streamlit chat history supports multi-turn follow-up questions grounded in SQLite evidence.</li>
</ul>

<!-- 19. FUTURE IMPROVEMENTS -->
<h2>19. Future Improvements</h2>
<p>Live RTSP/MAVLink/DJI Docked Drone API integration, GPS-to-pixel polygon geofencing, cross-session object re-identification, vector search, multi-camera correlation, async job queues, alert webhooks, and formal load benchmarking.</p>

<!-- 20. DEMONSTRATION VIDEOS & VOICEOVER -->
<h2>20. Demonstration Videos &amp; Voiceover</h2>
<p>Three demonstration videos showcase the prototype&#39;s key capabilities. Each video includes recorded voiceover narration synchronized with the actual application demonstration.</p>
<table>
  <tr><th>Demonstration</th><th>Coverage</th><th>Status</th></tr>
  <tr><td><a href="https://drive.google.com/file/d/1RZQxf6V5N60tA-USwF3-JMjUWh_EnEwq/view?usp=sharing" style="color:#1d4ed8;font-weight:600;text-decoration:underline;">Demo 01 – Video Processing, Object Detection &amp; Tracking</a></td><td>Video analysis, frame processing, YOLO detections, object tracking, metrics and evidence</td><td class="status-imp">Available (Google Drive)</td></tr>
  <tr><td><a href="https://drive.google.com/file/d/1fcDXVQb4k-oeLL_ADiVuuXcC3XgUj1Xj/view?usp=sharing" style="color:#1d4ed8;font-weight:600;text-decoration:underline;">Demo 02 – Contextual Analysis &amp; AI Security Analyst</a></td><td>Frame descriptions, vision-language analysis, security incidents, supporting evidence and AI analyst investigation</td><td class="status-imp">Available (Google Drive)</td></tr>
  <tr><td><a href="https://drive.google.com/file/d/13xTdZ3RqWLJltWqtt5rwoJ2qYtYS9naS/view?usp=sharing" style="color:#1d4ed8;font-weight:600;text-decoration:underline;">Demo 03 – Search, Analytics &amp; Architecture</a></td><td>Searchable frame indexing, object filters, session analytics, monitoring zones, security rules and system architecture</td><td class="status-imp">Available (Google Drive)</td></tr>
</table>

<!-- 21. CONCLUSION AND REFERENCES -->
<h2>21. Conclusion and References</h2>
<p>SkyGuard AI delivers an end-to-end, evidence-grounded Drone Security Analyst Agent prototype with canonical metric separation, AI scene understanding, SQLite frame-by-frame indexing, and 114 passing automated tests.</p>
<p><strong>References:</strong> <code>README.md</code> · <code>docs/ARCHITECTURE.md</code> · <code>docs/TESTING.md</code> · <code>docs/LIMITATIONS.md</code> · <code>submission/REPORT_CORRECTION_LOG.md</code> · <code>src/</code> · <code>tests/</code>.</p>

</body>
</html>
"""


def main() -> None:
    html_path = OUT_DIR / "_report_v1_2_tmp.html"
    html_path.write_text(HTML, encoding="utf-8")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(html_path.resolve().as_uri(), wait_until="networkidle")
            page.pdf(
                path=str(OUT_PDF),
                format="A4",
                print_background=True,
                display_header_footer=False,
            )
            browser.close()
    finally:
        if html_path.exists():
            html_path.unlink()
    print(f"Generated: {OUT_PDF} ({OUT_PDF.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
