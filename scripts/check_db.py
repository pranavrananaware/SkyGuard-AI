"""Quick DB state check script."""
import sqlite3
import os

db_path = os.path.join(os.path.dirname(__file__), "..", "data", "skyguard.db")
db = sqlite3.connect(db_path)
db.row_factory = sqlite3.Row
cur = db.cursor()

print("=== TABLES ===")
tables = cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()
for t in tables:
    print(" ", t[0])

print()
rows = cur.execute("SELECT session_id, name, status, is_simulated, created_at FROM monitoring_sessions ORDER BY created_at DESC").fetchall()
print(f"=== SESSIONS ({len(rows)}) ===")
for r in rows:
    d = dict(r)
    sid = d["session_id"][:8] if d["session_id"] else "N/A"
    print(f"  id={sid}... name={d['name']} status={d['status']} simulated={d['is_simulated']}")

print()
zones = cur.execute("SELECT COUNT(*) FROM facility_zones").fetchone()
print(f"Facility zones: {zones[0]}")

frames = cur.execute("SELECT COUNT(*) FROM frames").fetchone()
detections = cur.execute("SELECT COUNT(*) FROM detections").fetchone()
events = cur.execute("SELECT COUNT(*) FROM security_events").fetchone()
alerts = cur.execute("SELECT COUNT(*) FROM alerts").fetchone()
descriptions = cur.execute("SELECT COUNT(*) FROM frame_descriptions").fetchone()
print(f"Frames: {frames[0]}")
print(f"Detections: {detections[0]}")
print(f"Security events: {events[0]}")
print(f"Alerts: {alerts[0]}")
print(f"Frame descriptions: {descriptions[0]}")

db.close()
