"""Generate comprehensive 20-section FlytBase AI Engineer Assignment PDF report."""

from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(r"D:\SkyGuard AI")
SHOTS = ROOT / "docs" / "screenshots"
OUT_PDF = ROOT / "docs" / "SkyGuard_AI_Final_Report.pdf"


def img_uri(name: str) -> str:
    return (SHOTS / name).resolve().as_uri()


HTML = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>SkyGuard AI — Technical Implementation & Evaluation Report</title>
<style>
  @page {{
    size: A4 portrait;
    margin: 20mm 16mm 20mm 16mm;
    @top-left {{
      content: "SkyGuard AI — Drone Security Analyst Agent";
      font-size: 8pt;
      color: #64748b;
      font-family: 'Segoe UI', Arial, sans-serif;
    }}
    @top-right {{
      content: "FlytBase AI Engineer Assignment";
      font-size: 8pt;
      color: #64748b;
      font-family: 'Segoe UI', Arial, sans-serif;
    }}
    @bottom-left {{
      content: "Technical Implementation & Evaluation Report (v1.0)";
      font-size: 8pt;
      color: #64748b;
      font-family: 'Segoe UI', Arial, sans-serif;
    }}
    @bottom-right {{
      content: "Page " counter(page) " of " counter(pages);
      font-size: 8pt;
      color: #334155;
      font-weight: 600;
      font-family: 'Segoe UI', Arial, sans-serif;
    }}
  }}
  @page :first {{
    @top-left {{ content: none; }}
    @top-right {{ content: none; }}
    @bottom-left {{ content: none; }}
    @bottom-right {{ content: none; }}
  }}
  body {{
    font-family: 'Segoe UI', Arial, sans-serif;
    color: #1e293b;
    line-height: 1.48;
    font-size: 9.8pt;
    margin: 0;
  }}
  .cover {{
    page-break-after: always;
    display: flex;
    flex-direction: column;
    justify-content: center;
    min-height: 245mm;
    border-left: 6px solid #1e3a8a;
    padding-left: 26px;
  }}
  .cover .badge {{
    display: inline-block;
    background: #eff6ff;
    color: #1e3a8a;
    font-weight: 700;
    font-size: 8.5pt;
    letter-spacing: 0.6px;
    padding: 5px 12px;
    border-radius: 4px;
    margin-bottom: 16px;
    width: fit-content;
  }}
  .cover h1 {{
    font-size: 30pt;
    color: #0f172a;
    margin: 0 0 8px 0;
  }}
  .cover .subtitle {{
    font-size: 14pt;
    color: #334155;
    font-weight: 600;
    margin: 0 0 10px 0;
  }}
  .cover .desc {{
    font-size: 10.5pt;
    color: #475569;
    margin: 0 0 28px 0;
    max-width: 520px;
  }}
  .cover .meta-table {{
    width: 85%;
    border-collapse: collapse;
    margin-top: 12px;
  }}
  .cover .meta-table td {{
    border: 1px solid #e2e8f0;
    padding: 7px 10px;
    font-size: 9.5pt;
  }}
  .cover .meta-table td:first-child {{
    background: #f8fafc;
    font-weight: 600;
    width: 34%;
    color: #0f172a;
  }}
  h2 {{
    color: #0f172a;
    font-size: 13.5pt;
    border-bottom: 2px solid #1e3a8a;
    padding-bottom: 4px;
    margin-top: 18px;
    margin-bottom: 10px;
    page-break-after: avoid;
  }}
  h3 {{
    color: #1e3a8a;
    font-size: 10.8pt;
    margin-top: 12px;
    margin-bottom: 6px;
    page-break-after: avoid;
  }}
  p {{ margin: 0 0 8px 0; }}
  ul, ol {{ margin: 4px 0 10px 0; padding-left: 20px; }}
  li {{ margin-bottom: 3px; }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 8px 0 14px 0;
    font-size: 8.6pt;
    page-break-inside: auto;
  }}
  tr {{ page-break-inside: avoid; }}
  th, td {{
    border: 1px solid #cbd5e1;
    padding: 5px 7px;
    text-align: left;
    vertical-align: top;
  }}
  th {{
    background: #f1f5f9;
    color: #0f172a;
    font-weight: 600;
  }}
  .toc-table td {{ border: none; border-bottom: 1px dotted #cbd5e1; padding: 4px 6px; }}
  .diagram-box {{
    background: #f8fafc;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 10px;
    margin: 10px 0 14px 0;
    text-align: center;
    page-break-inside: avoid;
  }}
  .figure {{
    margin: 10px 0 14px 0;
    page-break-inside: avoid;
  }}
  .figure img {{
    width: 100%;
    height: auto;
    border: 1px solid #cbd5e1;
    border-radius: 4px;
  }}
  .caption {{
    font-size: 8.3pt;
    color: #475569;
    margin-top: 4px;
    text-align: center;
    font-style: italic;
  }}
  .callout {{
    background: #f8fafc;
    border-left: 4px solid #1e3a8a;
    padding: 8px 12px;
    margin: 8px 0 12px 0;
    font-size: 9.2pt;
    page-break-inside: avoid;
  }}
  .status-imp {{ color: #15803d; font-weight: 600; }}
  .status-part {{ color: #b45309; font-weight: 600; }}
  .status-not {{ color: #b91c1c; font-weight: 600; }}
  .status-pend {{ color: #1d4ed8; font-weight: 600; }}
  .page-break {{ page-break-before: always; }}
  code {{
    background: #f1f5f9;
    padding: 1px 4px;
    border-radius: 3px;
    font-size: 8.6pt;
    font-family: Consolas, monospace;
  }}
</style>
</head>
<body>

<!-- SECTION 1: COVER PAGE -->
<div class="cover">
  <div class="badge">FLYTBASE AI ENGINEER ASSIGNMENT</div>
  <h1>SkyGuard AI</h1>
  <div class="subtitle">Drone Security Analyst Agent</div>
  <div class="desc">Technical Implementation and Evaluation Report — Automated Surveillance Video Analysis, Multi-Frame Object Tracking, Scene Understanding, Frame-by-Frame Indexing, and Evidence-Grounded AI Security Analysis.</div>
  <table class="meta-table">
    <tr><td>Project Name</td><td>SkyGuard AI (Drone Security Analyst Agent)</td></tr>
    <tr><td>Candidate Name</td><td>Pranav Rananaware</td></tr>
    <tr><td>Submission Date</td><td>November 30, 2026</td></tr>
    <tr><td>Report Version</td><td>Version 1.0</td></tr>
    <tr><td>Application Stack</td><td>Python 3.12 · Streamlit · OpenCV · YOLOv8 · BoT-SORT · SQLite · Google Gemini</td></tr>
    <tr><td>Verification Status</td><td>114/114 pytest tests passed (19.47s) · 7-Page Live UI Verified</td></tr>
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
  <tr><td><strong>Section 12</strong></td><td>AI Security Analyst</td></tr>
  <tr><td><strong>Section 13</strong></td><td>Database Design and Data Model</td></tr>
  <tr><td><strong>Section 14</strong></td><td>Testing and Quality Assurance</td></tr>
  <tr><td><strong>Section 15</strong></td><td>Experimental Results and Scalability</td></tr>
  <tr><td><strong>Section 16</strong></td><td>AI-Assisted Development Workflow</td></tr>
  <tr><td><strong>Section 17</strong></td><td>Assumptions and Limitations</td></tr>
  <tr><td><strong>Section 18</strong></td><td>Future Improvements</td></tr>
  <tr><td><strong>Section 19</strong></td><td>Demonstration Videos</td></tr>
  <tr><td><strong>Section 20</strong></td><td>Conclusion and References</td></tr>
</table>

<div class="page-break"></div>

<!-- SECTION 2: EXECUTIVE SUMMARY -->
<h2>2. Executive Summary</h2>
<p>
  <strong>SkyGuard AI</strong> is a Python and Streamlit prototype of a Drone Security Analyst Agent designed to process recorded aerial and facility surveillance video, detect and track objects across frames, classify visual environments, evaluate security rules, index every frame in SQLite, and assist security operators through an evidence-grounded AI Security Analyst.
</p>
<p>
  Automated drone-based property monitoring reduces manual review overhead across large industrial yards, perimeters, and checkpoints. However, naive frame-by-frame object detectors inflate counts by counting the same physical vehicle or person repeatedly, lack environmental context, and risk fabricating location alerts when telemetry is simulated.
</p>
<ul>
  <li><strong>Implemented Capabilities:</strong> OpenCV video ingestion with SHA-256 deduplication; YOLOv8s detection + BoT-SORT/ByteTrack session-scoped tracking; Gemini Vision 15-category scene classification; configurable Facility Zones and consolidated security rules; 8-table SQLite persistence with multi-filter frame search; and a 7-page Streamlit dashboard with an AI Security Analyst (plus deterministic offline fallback).</li>
  <li><strong>Testing Outcomes:</strong> <code>114</code> automated <code>pytest</code> tests passed in <code>19.47s</code>; all <code>7</code> navigation pages plus Settings were browser-verified at <code>http://localhost:8501</code> with zero Streamlit exceptions.</li>
  <li><strong>Key Limitations:</strong> Telemetry is <strong>simulated</strong> (<code>DeterministicTelemetrySimulator</code>); there is <strong>no live drone or real GPS integration</strong>; track IDs are temporary within-session associations rather than physical identities; and security alerts are analytical indicators requiring human review.</li>
</ul>

<!-- SECTION 3: PROBLEM STATEMENT AND FEATURE SPECIFICATION -->
<h2>3. Problem Statement and Feature Specification</h2>
<p>
  Security teams monitoring large facilities need to turn raw aerial video into actionable, searchable evidence. SkyGuard AI addresses five core operator needs: (1) automated surveillance analysis, (2) contextual event detection, (3) historical video investigation, (4) searchable security evidence, and (5) AI-assisted security analysis.
</p>
<h3>Key Functional Requirements</h3>
<ol>
  <li><strong>FR-1 — Video &amp; Simulated Telemetry Ingestion:</strong> Extract frames at configurable intervals (<code>0.5s</code> default), compute SHA-256 hashes, and pair frames with deterministic simulated telemetry.</li>
  <li><strong>FR-2 — Detection, Tracking &amp; Scene Context:</strong> Run YOLOv8s detection, associate objects via BoT-SORT/ByteTrack, separate total detections from unique tracked objects and untracked detections, and classify scenes via Gemini Vision.</li>
  <li><strong>FR-3 — Indexing, Rules &amp; Grounded AI Analyst:</strong> Index all frames/detections/scenes in SQLite, evaluate security rules against Facility Zones, and answer operator questions strictly from stored SQLite evidence.</li>
</ol>
<h3>Non-Functional Considerations</h3>
<ul>
  <li><strong>Reliability:</strong> Deterministic offline fallback when Gemini API is unavailable; backward-compatible SQLite schema migrations.</li>
  <li><strong>Traceability:</strong> Single canonical aggregation service (<code>SessionAnalyticsService</code>) shared across Dashboard, Video Report, and Summarizer.</li>
  <li><strong>Maintainability &amp; Performance:</strong> Modular <code>src/</code> packages; configurable frame sampling (<code>0.5s</code>), image size (<code>800</code>), and near-duplicate VLM frame caching.</li>
</ul>

<div class="page-break"></div>

<!-- SECTION 4: REQUIREMENTS TRACEABILITY MATRIX -->
<h2>4. Requirements Traceability Matrix</h2>
<table>
  <tr>
    <th style="width:19%">Assignment Requirement</th>
    <th style="width:30%">SkyGuard AI Implementation</th>
    <th style="width:19%">Evidence / Source</th>
    <th style="width:12%">Status</th>
    <th style="width:20%">Notes / Limitations</th>
  </tr>
  <tr><td>Simulated drone telemetry processing</td><td><code>DeterministicTelemetrySimulator</code> generates lat/lon, altitude, speed, heading, battery, and zone per frame</td><td><code>src/telemetry/simulator.py</code></td><td class="status-imp">Implemented</td><td>Simulated telemetry only; not real drone GPS</td></tr>
  <tr><td>Video-frame processing</td><td><code>OpenCVVideoProcessor</code> + <code>VideoIngestionService</code> extracts <code>.jpg</code> frames at <code>0.5s</code> default</td><td><code>src/video/processor.py</code>, <code>ingestion_service.py</code></td><td class="status-imp">Implemented</td><td>Uploaded/recorded video files only; no live RTSP/drone stream</td></tr>
  <tr><td>Object and event analysis</td><td><code>YOLODetector</code> (<code>yolov8s.pt</code>) + <code>YOLOObjectTracker</code> (<code>botsort.yaml</code>) + <code>RuleEvaluationService</code></td><td><code>src/vision/</code>, <code>src/events/</code></td><td class="status-imp">Implemented</td><td>Track IDs are session-scoped associations, not physical identities</td></tr>
  <tr><td>Contextual logging</td><td><code>FrameDescriptionService</code> logs scene category, confidence, features, and YOLO/VLM disagreements</td><td><code>src/vision/vlm.py</code></td><td class="status-imp">Implemented</td><td>Requires <code>GOOGLE_API_KEY</code>; falls back to <code>Unknown</code> offline</td></tr>
  <tr><td>Predefined security/safety alert rules</td><td>Restricted zone, after-hours activity, and possible loitering rules + incident consolidation</td><td><code>src/events/rules.py</code>, <code>service.py</code></td><td class="status-imp">Implemented</td><td>Alerts are analytical indicators, not confirmed breaches</td></tr>
  <tr><td>Frame-by-frame indexing</td><td>SQLite <code>frames</code>, <code>detections</code>, <code>frame_descriptions</code> + <code>SQLiteFrameSearchService</code></td><td><code>src/database/schema.py</code>, <code>src/indexing/search.py</code></td><td class="status-imp">Implemented</td><td>Supports keyword, class, confidence, zone, session, scene filters</td></tr>
  <tr><td>Feature specification &amp; Architecture</td><td>Documented in <code>README.md</code> and <code>docs/ARCHITECTURE.md</code></td><td><code>README.md</code>, <code>docs/ARCHITECTURE.md</code></td><td class="status-imp">Implemented</td><td>Grounded in actual <code>src/</code> implementation</td></tr>
  <tr><td>AI-generated component</td><td>Gemini Vision scene classification + <code>GroundedSecurityAnalystAgent</code></td><td><code>src/vision/vlm.py</code>, <code>src/agent/analyst.py</code></td><td class="status-imp">Implemented</td><td>Includes deterministic <code>offline_fallback</code></td></tr>
  <tr><td>QA test cases &amp; Testing docs</td><td>21 <code>pytest</code> files (114 passed in 19.47s) + <code>docs/TESTING.md</code></td><td><code>tests/</code>, <code>docs/TESTING.md</code></td><td class="status-imp">Implemented</td><td>Automated unit/integration + manual browser verification</td></tr>
  <tr><td>README and setup instructions</td><td>Installation, <code>.env</code>, run, and test instructions</td><td><code>README.md</code></td><td class="status-imp">Implemented</td><td>Verified against <code>requirements.txt</code></td></tr>
  <tr><td>Design artifacts &amp; PDF report</td><td><code>docs/ARCHITECTURE.md</code>, <code>docs/FINAL_REPORT.md</code>, <code>docs/SkyGuard_AI_Final_Report.pdf</code></td><td><code>docs/</code></td><td class="status-imp">Implemented</td><td>Includes 14 genuine screenshots</td></tr>
  <tr><td>Assumptions &amp; model/tool justifications</td><td>Documented in <code>docs/LIMITATIONS.md</code> &amp; Section 6/17</td><td><code>docs/LIMITATIONS.md</code></td><td class="status-imp">Implemented</td><td>Honest prototype vs. production distinction</td></tr>
  <tr><td>AI-assisted development docs</td><td>Documented in Section 16</td><td><code>docs/FINAL_REPORT.md</code> §16</td><td class="status-imp">Implemented</td><td>Gemini + Antigravity coding assistant</td></tr>
  <tr><td>Demonstration videos &amp; references</td><td>3 video entries prepared in Section 19</td><td><code>docs/FINAL_REPORT.md</code> §19</td><td class="status-pend">Pending Submission</td><td>Screen recordings &amp; Google Drive links pending</td></tr>
</table>

<div class="page-break"></div>

<!-- SECTION 5: SYSTEM ARCHITECTURE -->
<h2>5. System Architecture</h2>
<p>
  SkyGuard AI follows a modular pipeline architecture backed by SQLite persistence. Ingestion, YOLOv8 detection/tracking, and rule evaluation execute <strong>synchronously</strong> per analysis run; telemetry is <strong>simulated</strong>; and Gemini Vision/LLM calls are <strong>externally API-dependent</strong> with deterministic offline fallbacks.
</p>
<div class="diagram-box">
  <svg viewBox="0 0 760 205" width="100%" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Arial, sans-serif" font-size="10.5">
    <rect x="10" y="75" width="118" height="52" rx="6" fill="#eff6ff" stroke="#1e3a8a"/>
    <text x="69" y="96" text-anchor="middle" font-weight="600" fill="#0f172a">Video Ingestion</text>
    <text x="69" y="112" text-anchor="middle" font-size="9" fill="#475569">OpenCV + Sim Tel</text>
    <line x1="128" y1="101" x2="155" y2="101" stroke="#64748b" stroke-width="1.5"/>
    <rect x="155" y="75" width="132" height="52" rx="6" fill="#f0fdf4" stroke="#15803d"/>
    <text x="221" y="96" text-anchor="middle" font-weight="600" fill="#14532d">YOLOv8 + BoT-SORT</text>
    <text x="221" y="112" text-anchor="middle" font-size="9" fill="#475569">Detect &amp; Track IDs</text>
    <line x1="287" y1="101" x2="314" y2="101" stroke="#64748b" stroke-width="1.5"/>
    <rect x="314" y="75" width="122" height="52" rx="6" fill="#fefce8" stroke="#ca8a04"/>
    <text x="375" y="96" text-anchor="middle" font-weight="600" fill="#713f12">SQLite DB</text>
    <text x="375" y="112" text-anchor="middle" font-size="9" fill="#475569">8 Tables (skyguard.db)</text>
    <line x1="436" y1="101" x2="464" y2="50" stroke="#64748b" stroke-width="1.5"/>
    <line x1="436" y1="101" x2="464" y2="150" stroke="#64748b" stroke-width="1.5"/>
    <rect x="464" y="24" width="138" height="52" rx="6" fill="#faf5ff" stroke="#7e22ce"/>
    <text x="533" y="45" text-anchor="middle" font-weight="600" fill="#581c87">Gemini Vision</text>
    <text x="533" y="61" text-anchor="middle" font-size="9" fill="#475569">15 Scene Categories</text>
    <rect x="464" y="124" width="138" height="52" rx="6" fill="#fef2f2" stroke="#b91c1c"/>
    <text x="533" y="145" text-anchor="middle" font-weight="600" fill="#7f1d1d">Security Rules</text>
    <text x="533" y="161" text-anchor="middle" font-size="9" fill="#475569">Zones &amp; Consolidation</text>
    <line x1="602" y1="50" x2="628" y2="101" stroke="#64748b" stroke-width="1.5"/>
    <line x1="602" y1="150" x2="628" y2="101" stroke="#64748b" stroke-width="1.5"/>
    <rect x="628" y="75" width="122" height="52" rx="6" fill="#eff6ff" stroke="#1e3a8a"/>
    <text x="689" y="96" text-anchor="middle" font-weight="600" fill="#0f172a">Streamlit UI</text>
    <text x="689" y="112" text-anchor="middle" font-size="9" fill="#475569">7 Pages + AI Analyst</text>
  </svg>
</div>

<!-- SECTION 6: TECHNOLOGY STACK AND DESIGN DECISIONS -->
<h2>6. Technology Stack and Design Decisions</h2>
<table>
  <tr><th>Technology</th><th>Role</th><th>Why Selected</th><th>Actual Implementation</th></tr>
  <tr><td>Python 3.12 + Streamlit (<code>&gt;=1.39.0</code>)</td><td>Web UI &amp; App Runtime</td><td>Rapid multi-page SaaS UI without separate frontend build</td><td><code>app.py</code>, <code>src/dashboard/</code> (7 pages + Settings)</td></tr>
  <tr><td>OpenCV (<code>&gt;=4.10.0</code>)</td><td>Video Processing</td><td>Reliable frame extraction &amp; metadata inspection</td><td><code>src/video/processor.py</code> (<code>0.5s</code> default interval)</td></tr>
  <tr><td>Ultralytics YOLOv8 (<code>&gt;=8.3.0</code>)</td><td>Object Detection</td><td>Fast, accurate COCO detection; native tracker integration</td><td><code>yolov8s.pt</code>, <code>conf=0.50</code>, <code>iou=0.50</code>, <code>imgsz=800</code></td></tr>
  <tr><td>BoT-SORT / ByteTrack</td><td>Multi-Frame Tracking</td><td>BoT-SORT handles camera motion better than ByteTrack</td><td><code>botsort.yaml</code> (default), session-scoped <code>track_id</code></td></tr>
  <tr><td>Google Gemini (<code>gemini-3.5-flash-lite</code>)</td><td>VLM &amp; AI Analyst</td><td>Structured JSON scene output + low-latency Q&amp;A</td><td><code>src/vision/vlm.py</code>, <code>src/agent/analyst.py</code></td></tr>
  <tr><td>SQLite (<code>data/skyguard.db</code>)</td><td>Persistence &amp; Search</td><td>Zero-config relational DB with foreign keys &amp; indexes</td><td><code>src/database/schema.py</code> (8 tables)</td></tr>
  <tr><td>Pydantic (<code>&gt;=2.9.0</code>) &amp; Pytest (<code>&gt;=8.3.0</code>)</td><td>Validation &amp; QA</td><td>Strict config/query models &amp; automated regression suite</td><td><code>tests/</code> (114 tests passing)</td></tr>
</table>
<p>
  <strong>Design Trade-offs:</strong> Gemini Vision was chosen over standalone CLIP/BLIP because it provides structured JSON scene categories plus natural-language descriptions in a single API call without hosting a local VLM. BoT-SORT was chosen as the default over ByteTrack for aerial camera-motion resilience. SQLite was chosen over PostgreSQL for zero-setup portability in a single-node prototype.
</p>

<div class="page-break"></div>

<!-- SECTION 7: VIDEO INGESTION AND PROCESSING -->
<h2>7. Video Ingestion and Processing</h2>
<p>
  Users upload or select <code>.mp4</code> videos on the <strong>Analyze Video</strong> page. <code>OpenCVVideoProcessor</code> validates file size (<code>max_video_size_mb=200</code>), extracts metadata (duration, FPS, resolution), and computes a SHA-256 hash to build a deterministic <code>session_id</code>. Frames are sampled at <code>0.5s</code> (default) up to <code>300</code> frames, saved to <code>data/frames/&lt;session_id&gt;/</code>, and paired with simulated telemetry (defaulting to <code>route_id="unmapped"</code>).
</p>
<div class="figure">
  <img src="{img_uri('analyze_video.png')}" alt="Analyze Video">
  <div class="caption">Figure 1: Analyze Video page — upload interface, sampling/tracker settings, and session selector.</div>
</div>
<div class="figure">
  <img src="{img_uri('video_report.png')}" alt="Video Report Overview">
  <div class="caption">Figure 2: Video Report (Overview) — canonical object counts, tracking quality, and AI Environment Overview for 17450865_3840_2160_50fps.mp4.</div>
</div>

<div class="page-break"></div>

<!-- SECTION 8: OBJECT DETECTION AND TRACKING -->
<h2>8. Object Detection and Tracking</h2>
<p>
  <code>DetectionInferenceService</code> runs <code>yolov8s.pt</code> (<code>conf=0.50</code>, <code>iou=0.50</code>, <code>imgsz=800</code>) with BoT-SORT tracking enabled by default. The system strictly separates:
</p>
<ul>
  <li><strong>Total Frame Detections:</strong> Every bounding-box observation across sampled frames (e.g., <code>186</code> on <code>17450865</code>).</li>
  <li><strong>Unique Tracked Objects:</strong> Distinct session-scoped <code>track_id</code>s, each assigned to its dominant class (e.g., <code>20</code> on <code>17450865</code>: <code>14</code> Person + <code>2</code> Car + <code>3</code> Motorcycle + <code>1</code> Bicycle).</li>
  <li><strong>Untracked Detections:</strong> Detections where the tracker could not associate a <code>track_id</code> (<code>45</code> on <code>17450865</code>), preserved separately rather than dropped.</li>
</ul>
<p><em>Note: Track IDs represent temporary within-session associations and do not establish permanent real-world identities.</em></p>
<div class="figure">
  <img src="{img_uri('video_report_objects.png')}" alt="Objects Tab">
  <div class="caption">Figure 3: Video Report (Objects Tab) — per-class unique tracked objects (summing to 20), total detections (186), and untracked detections (45).</div>
</div>
<div class="figure">
  <img src="{img_uri('tracking_container_yard.jpg')}" alt="Container Yard Tracking">
  <div class="caption">Figure 4: Annotated evidence frames from 6585382-uhd_2560_1440_30fps.mp4 showing persistent Truck #1 and Person #7/#10 track IDs across frames.</div>
</div>
<div class="figure">
  <img src="{img_uri('tracking_roadway.jpg')}" alt="Roadway Tracking">
  <div class="caption">Figure 5: Annotated evidence frames showing Car #1 tracked across sampled roadway frames with explicit within-session association disclaimer.</div>
</div>

<div class="page-break"></div>

<!-- SECTION 9: SCENE UNDERSTANDING AND CONTEXT -->
<h2>9. Scene Understanding and Context</h2>
<p>
  <code>FrameDescriptionService</code> sends sampled frames to <code>GeminiVLMProvider</code> (<code>gemini-3.5-flash-lite</code>) with a structured JSON prompt covering 15 scene categories (e.g., <code>Road / Roadway</code>, <code>Loading / Unloading Area</code>, <code>Industrial Area</code>, <code>Gate / Checkpoint</code>, <code>Unknown</code>). Results are aggregated into <code>EnvironmentSummary</code> and <code>SceneTimelineEntry</code> transitions. All scene classifications are model estimates and can be incorrect.
</p>
<div class="figure">
  <img src="{img_uri('video_report_timeline.png')}" alt="Timeline Tab">
  <div class="caption">Figure 6: Video Report (Timeline Tab) — chronological AI scene classification timeline and incident summary.</div>
</div>
<div class="figure">
  <img src="{img_uri('video_report_evidence.png')}" alt="Evidence Tab">
  <div class="caption">Figure 7: Video Report (Evidence Tab) — annotated frames with bounding boxes, track IDs, and AI scene captions.</div>
</div>

<div class="page-break"></div>

<!-- SECTION 10: SECURITY EVENT DETECTION AND ALERTS -->
<h2>10. Security Event Detection and Alerts</h2>
<p>
  <code>RuleEvaluationService</code> evaluates restricted-zone presence, after-hours activity (<code>06:00</code>–<code>20:00</code> UTC), and possible loitering against configured <strong>Facility Zones</strong>. Unmapped routes default to <code>"Unknown / Not Configured"</code> so simulated routes never fabricate restricted-zone breaches. Repeated frame triggers for the same tracked object are consolidated by <code>consolidate_security_incidents()</code>. Alerts are analytical indicators requiring human review.
</p>
<div class="figure">
  <img src="{img_uri('security_activity.png')}" alt="Security Activity">
  <div class="caption">Figure 8: Security Activity — consolidated incident cards with severity breakdown (Critical: 1, High: 26, Medium: 37).</div>
</div>
<div class="figure">
  <img src="{img_uri('facility_zones.png')}" alt="Facility Zones">
  <div class="caption">Figure 9: Facility Zones — configurable monitoring zones (7 total, 7 enabled, 5 High/Critical).</div>
</div>

<div class="page-break"></div>

<!-- SECTION 11: FRAME-BY-FRAME INDEXING AND SEARCH -->
<h2>11. Frame-by-Frame Indexing and Search</h2>
<p>
  Every extracted frame is indexed in SQLite (<code>frames</code>, <code>detections</code>, <code>frame_descriptions</code>) with timestamps, session IDs, zone labels, object classes, confidence scores, track IDs, and AI scene categories. <code>SQLiteFrameSearchService</code> joins these tables using indexed columns (<code>idx_frames_timestamp</code>, <code>idx_detections_object_label</code>, <code>idx_detections_track_id</code>) so operators can investigate historical footage by object, keyword, confidence, zone, or scene.
</p>
<div class="figure">
  <img src="{img_uri('search.png')}" alt="Search Page">
  <div class="caption">Figure 10: Search page — filtered by Person with scoped KPIs: Unique Objects (This Page), Matching Frames (Total), and Detections (This Page).</div>
</div>

<div class="page-break"></div>

<!-- SECTION 12: AI SECURITY ANALYST -->
<h2>12. AI Security Analyst</h2>
<p>
  <code>GroundedSecurityAnalystAgent</code> parses operator questions into structured SQLite queries, retrieves matching <code>EvidenceFrame</code>s and <code>SecurityEventRecord</code>s via <code>SQLiteEvidenceRetriever</code>, and generates answers using <code>GeminiLLMClient</code> (<code>maxOutputTokens=2048</code>, appending an explicit truncation notice if <code>finishReason == "MAX_TOKENS"</code>) or deterministic <code>offline_fallback</code>. All responses label simulated telemetry and distinguish detections from verified breaches.
</p>
<div class="figure">
  <img src="{img_uri('ai_analyst.png')}" alt="AI Security Analyst">
  <div class="caption">Figure 11: AI Security Analyst — response to "What security incidents occurred?" grounded in SQLite evidence with simulated telemetry disclaimers.</div>
</div>

<div class="page-break"></div>

<!-- SECTION 13: DATABASE DESIGN AND DATA MODEL -->
<h2>13. Database Design and Data Model</h2>
<p>
  <code>src/database/schema.py</code> defines 8 SQLite tables with foreign-key constraints and 16 indexes: <code>monitoring_sessions</code>, <code>telemetry</code>, <code>frames</code>, <code>detections</code>, <code>security_events</code>, <code>facility_zones</code>, <code>frame_descriptions</code>, and <code>alerts</code>. Backward-compatible column migrations are handled automatically in <code>SQLiteRepository._ensure_backward_compatible_columns()</code>.
</p>
<div class="diagram-box">
  <svg viewBox="0 0 760 185" width="100%" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Arial, sans-serif" font-size="9.5">
    <rect x="15" y="65" width="145" height="55" rx="5" fill="#eff6ff" stroke="#1e3a8a"/>
    <text x="87" y="85" text-anchor="middle" font-weight="700">monitoring_sessions</text>
    <text x="87" y="101" text-anchor="middle" fill="#475569">PK: session_id</text>
    <line x1="160" y1="92" x2="210" y2="92" stroke="#475569" stroke-width="1.3"/>
    <rect x="210" y="65" width="135" height="55" rx="5" fill="#f0fdf4" stroke="#15803d"/>
    <text x="277" y="85" text-anchor="middle" font-weight="700">frames</text>
    <text x="277" y="101" text-anchor="middle" fill="#475569">PK: frame_id | FK: session_id</text>
    <line x1="345" y1="80" x2="410" y2="38" stroke="#475569" stroke-width="1.3"/>
    <line x1="345" y1="92" x2="410" y2="92" stroke="#475569" stroke-width="1.3"/>
    <line x1="345" y1="105" x2="410" y2="148" stroke="#475569" stroke-width="1.3"/>
    <rect x="410" y="12" width="155" height="44" rx="5" fill="#fefce8" stroke="#ca8a04"/>
    <text x="487" y="31" text-anchor="middle" font-weight="700">detections</text>
    <text x="487" y="46" text-anchor="middle" fill="#475569">PK: detection_id | track_id</text>
    <rect x="410" y="70" width="155" height="44" rx="5" fill="#faf5ff" stroke="#7e22ce"/>
    <text x="487" y="89" text-anchor="middle" font-weight="700">frame_descriptions</text>
    <text x="487" y="104" text-anchor="middle" fill="#475569">PK: frame_id | scene_category</text>
    <rect x="410" y="128" width="155" height="44" rx="5" fill="#fef2f2" stroke="#b91c1c"/>
    <text x="487" y="147" text-anchor="middle" font-weight="700">security_events</text>
    <text x="487" y="162" text-anchor="middle" fill="#475569">PK: event_id | severity, zone</text>
    <line x1="565" y1="150" x2="605" y2="150" stroke="#475569" stroke-width="1.3"/>
    <rect x="605" y="128" width="140" height="44" rx="5" fill="#f1f5f9" stroke="#475569"/>
    <text x="675" y="147" text-anchor="middle" font-weight="700">alerts / facility_zones</text>
    <text x="675" y="162" text-anchor="middle" fill="#475569">FK: event_id / zone_id</text>
  </svg>
</div>

<!-- SECTION 14: TESTING AND QUALITY ASSURANCE -->
<h2>14. Testing and Quality Assurance</h2>
<p>
  <strong>Automated Test Result:</strong> <code>python -m pytest tests/ -v --tb=short</code> &rarr; <strong>114 passed in 19.47 seconds</strong> across 21 test files. Separately, manual browser verification covered all <strong>7 navigation pages plus Settings</strong> at <code>http://localhost:8501</code> with zero Streamlit exceptions.
</p>
<table>
  <tr><th>Test Case</th><th>Scenario</th><th>Expected Result</th><th>Actual Result</th><th>Status</th></tr>
  <tr><td><code>test_100_frames_same_object_counts_as_one_unique_object</code></td><td>100 frames with <code>track_id=1</code></td><td>1 unique object, 100 detections</td><td>1 unique, 100 detections</td><td class="status-imp">PASSED</td></tr>
  <tr><td><code>test_session_scoped_tracks_and_untracked_and_dynamic_classes_survive_restart</code></td><td>Same <code>track_id=1</code> in 2 sessions + untracked + offline analyst</td><td>2 unique trucks, 3 total unique, <code>offline_fallback</code></td><td>Exact match</td><td class="status-imp">PASSED</td></tr>
  <tr><td><code>test_consistent_counts_and_track_class_consistency</code></td><td>Mixed security/non-security classes + flickering track</td><td>Overview, KPIs &amp; Objects agree (1 unique, 4 dets)</td><td>Exact match</td><td class="status-imp">PASSED</td></tr>
  <tr><td><code>test_unmapped_route_never_triggers_fake_restricted_zone</code></td><td>Unmapped route evaluation</td><td>Zero fake restricted-zone breaches</td><td>0 breaches</td><td class="status-imp">PASSED</td></tr>
  <tr><td><code>test_gemini_llm_truncation_notice</code></td><td><code>finishReason == "MAX_TOKENS"</code></td><td>Appends truncation notice</td><td>Notice appended</td><td class="status-imp">PASSED</td></tr>
</table>
<div class="figure">
  <img src="{img_uri('dashboard.png')}" alt="Dashboard">
  <div class="caption">Figure 12: Dashboard — global KPIs (8 Videos Analyzed, 107 Unique Tracked Objects, 64 Security Incidents) verified with zero errors.</div>
</div>

<div class="page-break"></div>

<!-- SECTION 15: EXPERIMENTAL RESULTS AND SCALABILITY -->
<h2>15. Experimental Results and Scalability</h2>
<p>Three real <code>.mp4</code> videos were analyzed end-to-end through ingestion, YOLOv8s + BoT-SORT, security rules, and Gemini Vision (4 sampled frames each):</p>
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
  <tr><td>Tracking Association</td><td>75.8%</td><td>63.2%</td><td>85.8%</td></tr>
  <tr><td>Security Incidents</td><td>0</td><td>1 (MEDIUM, Possible Loitering)</td><td>0</td></tr>
  <tr><td>Dominant AI Scene</td><td>Road / Roadway (100%)</td><td>Loading/Unloading (75%), Industrial (25%)</td><td>Gate / Checkpoint (100%)</td></tr>
</table>
<p>
  <strong>Scalability Discussion:</strong> No formal enterprise load test was performed; the 3-video experiments serve as prototype validation. Frame sampling (<code>0.5s</code> vs <code>1.0s</code>) directly trades temporal granularity against OpenCV/YOLO CPU time and disk storage. Gemini API latency (~11–16s for 4 frames) is mitigated by sampling and near-duplicate frame caching. Future production scaling requires async worker queues and PostgreSQL/vector indexing.
</p>

<!-- SECTION 16: AI-ASSISTED DEVELOPMENT WORKFLOW -->
<h2>16. AI-Assisted Development Workflow</h2>
<table>
  <tr><th>AI Tool</th><th>Task</th><th>Contribution</th><th>Human Validation / Customization</th></tr>
  <tr><td>Google Gemini (<code>gemini-3.5-flash-lite</code>)</td><td>In-app VLM &amp; Analyst</td><td>Scene classification JSON &amp; grounded Q&amp;A</td><td>Prompt engineering, JSON fallback, truncation notice</td></tr>
  <tr><td>Antigravity AI Coding Assistant</td><td>Architecture, Code, QA, Docs</td><td>Modular services, bug fixes, 114 pytest tests, Playwright screenshots, PDF report</td><td>Code review, live UI verification, metric consistency checks</td></tr>
</table>

<!-- SECTION 17: ASSUMPTIONS AND LIMITATIONS -->
<h2>17. Assumptions and Limitations</h2>
<ul>
  <li><strong>Simulated Telemetry &amp; No Live Drone:</strong> Uses <code>DeterministicTelemetrySimulator</code> on recorded files; no real GPS or live drone stream.</li>
  <li><strong>No Physical Identity Recognition:</strong> Track IDs are temporary within-session associations, not facial/license-plate identities.</li>
  <li><strong>Analytical Indicators Only:</strong> Security alerts are algorithmic rule triggers and do not confirm real-world intrusions.</li>
  <li><strong>Model &amp; API Dependencies:</strong> YOLOv8 can produce false positives/negatives; tracking degrades under fast motion (63.2%–85.8%); live VLM/LLM requires Gemini API quota.</li>
</ul>

<!-- SECTION 18: FUTURE IMPROVEMENTS -->
<h2>18. Future Improvements</h2>
<p>Planned future enhancements (not yet implemented): live RTSP/MAVLink/DJI Docked Drone API integration, real GPS-to-pixel polygon geofencing, object re-identification across sessions, vector search over frame embeddings, multi-camera correlation, async job queues, alert webhooks, and formal load benchmarking.</p>

<!-- SECTION 19: DEMONSTRATION VIDEOS -->
<h2>19. Demonstration Videos</h2>
<p><em>Note: The assignment requires screen-recorded videos with voiceover explaining the solution. Links below are placeholders until recordings are uploaded.</em></p>
<table>
  <tr><th>Video</th><th>Title &amp; Purpose</th><th>Scope</th><th>Google Drive Link</th></tr>
  <tr><td><strong>Video 1</strong></td><td>Video Processing &amp; Object Detection</td><td>Upload, frame extraction, YOLOv8 detection, BoT-SORT tracking, frame descriptions (with voiceover)</td><td><code>[Google Drive Link Placeholder]</code></td></tr>
  <tr><td><strong>Video 2</strong></td><td>Security Analyst &amp; Contextual Reasoning</td><td>Scene understanding, security incidents, context summaries, AI Analyst follow-ups &amp; recommendations (with voiceover)</td><td><code>[Google Drive Link Placeholder]</code></td></tr>
  <tr><td><strong>Video 3</strong></td><td>Scalability Testing &amp; Innovative Features</td><td>Multi-video experiments, frame indexing, search, performance metrics &amp; limitations (with voiceover)</td><td><code>[Google Drive Link Placeholder]</code></td></tr>
</table>

<!-- SECTION 20: CONCLUSION AND REFERENCES -->
<h2>20. Conclusion and References</h2>
<p>
  SkyGuard AI demonstrates an end-to-end, evidence-grounded Drone Security Analyst Agent prototype with canonical object/track separation, AI scene understanding, SQLite frame-by-frame indexing, and 114 passing automated tests.
</p>
<p><strong>References:</strong> <code>README.md</code> · <code>docs/ARCHITECTURE.md</code> · <code>docs/TESTING.md</code> · <code>docs/LIMITATIONS.md</code> · <code>src/</code> · <code>tests/</code> · <code>docs/screenshots/settings.png</code>.</p>

</body>
</html>
"""


def main() -> None:
    html_path = ROOT / "docs" / "_report_tmp.html"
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
