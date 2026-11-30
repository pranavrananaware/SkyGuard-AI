"""Generate v1.2 PDF from v1.1 generator with updated Demo 03 title and clickable Drive links."""

from pathlib import Path
import subprocess
import sys

ROOT = Path(r"D:\SkyGuard AI")
src = (ROOT / "scripts" / "generate_submission_v1_1_pdf.py").read_text(encoding="utf-8")

src = src.replace("SkyGuard_AI_FlytBase_Final_Report_v1.1.pdf", "SkyGuard_AI_FlytBase_Final_Report_v1.2.pdf")
src = src.replace("Version 1.1", "Version 1.2")
src = src.replace("(v1.1)", "(v1.2)")
src = src.replace("_report_v1_1_tmp.html", "_report_v1_2_tmp.html")
src = src.replace(
    '<tr><td>Demonstration videos &amp; voiceover</td><td>3 planned videos in Section 20</td><td>Section 20</td><td class="status-pend">Pending Submission</td><td>Pending screen recording &amp; Drive links</td></tr>',
    '<tr><td>Demonstration videos &amp; voiceover</td><td>3 narrated videos uploaded to Google Drive (Section 20)</td><td>Section 20</td><td class="status-imp">Implemented</td><td>Clickable Drive links in Section 20</td></tr>',
)

old_sec20 = """<!-- 20. DEMONSTRATION VIDEOS -->
<h2>20. Demonstration Videos</h2>
<p><em>All three videos require voiceover explaining the solution. Currently marked Pending recording until screen recordings are uploaded.</em></p>
<table>
  <tr><th>Video</th><th>Title &amp; Scope</th><th>Status</th><th>Google Drive Link</th></tr>
  <tr><td><strong>Video 1</strong></td><td>Video Processing &amp; Object Detection (upload, extraction, YOLO, BoT-SORT, Overview/Objects, annotated frames)</td><td class="status-pend">Pending recording</td><td><code>[Google Drive Link Placeholder]</code></td></tr>
  <tr><td><strong>Video 2</strong></td><td>Security Analyst &amp; Contextual Reasoning (scene understanding, Security Activity, AI Analyst, follow-ups)</td><td class="status-pend">Pending recording</td><td><code>[Google Drive Link Placeholder]</code></td></tr>
  <tr><td><strong>Video 3</strong></td><td>Experiments, Indexing &amp; Scalability (multi-video experiments, Search, filters, metrics, limitations)</td><td class="status-pend">Pending recording</td><td><code>[Google Drive Link Placeholder]</code></td></tr>
</table>"""

new_sec20 = """<!-- 20. DEMONSTRATION VIDEOS & VOICEOVER -->
<h2>20. Demonstration Videos &amp; Voiceover</h2>
<p>Three demonstration videos showcase the prototype&#39;s key capabilities. Each video includes recorded voiceover narration synchronized with the actual application demonstration.</p>
<table>
  <tr><th>Demonstration</th><th>Coverage</th><th>Status</th></tr>
  <tr><td><a href="https://drive.google.com/file/d/1RZQxf6V5N60tA-USwF3-JMjUWh_EnEwq/view?usp=sharing" style="color:#1d4ed8;font-weight:600;text-decoration:underline;">Demo 01 – Video Processing, Object Detection &amp; Tracking</a></td><td>Video analysis, frame processing, YOLO detections, object tracking, metrics and evidence</td><td class="status-imp">Available (Google Drive)</td></tr>
  <tr><td><a href="https://drive.google.com/file/d/1fcDXVQb4k-oeLL_ADiVuuXcC3XgUj1Xj/view?usp=sharing" style="color:#1d4ed8;font-weight:600;text-decoration:underline;">Demo 02 – Contextual Analysis &amp; AI Security Analyst</a></td><td>Frame descriptions, vision-language analysis, security incidents, supporting evidence and AI analyst investigation</td><td class="status-imp">Available (Google Drive)</td></tr>
  <tr><td><a href="https://drive.google.com/file/d/13xTdZ3RqWLJltWqtt5rwoJ2qYtYS9naS/view?usp=sharing" style="color:#1d4ed8;font-weight:600;text-decoration:underline;">Demo 03 – Search, Analytics &amp; Architecture</a></td><td>Searchable frame indexing, object filters, session analytics, monitoring zones, security rules and system architecture</td><td class="status-imp">Available (Google Drive)</td></tr>
</table>"""

assert old_sec20 in src, "old_sec20 not found"
src = src.replace(old_sec20, new_sec20)

out_gen = ROOT / "scripts" / "generate_submission_v1_2_pdf.py"
out_gen.write_text(src, encoding="utf-8")
subprocess.run([sys.executable, str(out_gen)], check=True)
