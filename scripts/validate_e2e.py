"""
SkyGuard AI — End-to-End Validation Script
Analyzes 3 test videos and records all metrics.
Run from project root: python scripts/validate_e2e.py
"""
import sys
import time
import json
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import get_config
from src.database.repository import SQLiteRepository
from src.context.zone_repository import FacilityZoneRepository
from src.events.repository import SecurityEventRepository
from src.events.models import EventFilterQuery, SecurityRuleConfig
from src.video.ingestion_service import VideoIngestionService
from src.vision.inference_service import DetectionInferenceService
from src.vision.yolo_detector import YOLODetector
from src.events.service import EventGenerationService
from src.vision.vlm import FrameDescriptionService, build_configured_vlm_provider
from src.indexing.aggregation import SessionAnalyticsService

config = get_config()

# 3 test videos: (filename, category, interval_sec)
TEST_VIDEOS = [
    ("17450865_3840_2160_50fps.mp4", "people (urban pedestrians/cyclists)", 0.5),
    ("6585382-uhd_2560_1440_30fps.mp4", "vehicles (container yard)", 1.0),
    ("3622523-uhd_2562_1440_30fps.mp4", "mixed/changing environment", 0.5),
]

RESULTS = []


def analyze_video(filename: str, category: str, interval: float) -> dict:
    video_path = config.uploaded_videos_dir / filename
    if not video_path.exists():
        print(f"  ✗ VIDEO NOT FOUND: {video_path}")
        return {"error": f"not found: {filename}"}

    print(f"\n{'='*60}")
    print(f"ANALYZING: {filename}")
    print(f"Category: {category} | Interval: {interval}s")
    print(f"{'='*60}")

    repo = SQLiteRepository(config.sqlite_db_path)
    repo.initialize()

    # --- Ingest video ---
    t0 = time.time()
    ingestion_svc = VideoIngestionService(repository=repo, config=config)
    print("  [1] Ingesting video...")
    result = ingestion_svc.ingest_video(
        video_path=video_path,
        interval_sec=interval,
        route_id="unmapped",
        duplicate_strategy="replace",  # force fresh analysis each time
    )
    ingest_time = time.time() - t0

    if result.status == "failed":
        print(f"      INGEST FAILED: {result.error_message}")
        return {"filename": filename, "error": result.error_message}

    session_id = result.session_id
    duration_sec = result.metadata.duration_sec if result.metadata else 0
    fps = result.metadata.fps if result.metadata else 0
    resolution = f"{result.metadata.width}x{result.metadata.height}" if result.metadata else "N/A"

    print(f"      Session ID: {session_id}")
    print(f"      Status: {result.status}")
    print(f"      Frames extracted: {result.frames_extracted}")
    print(f"      Ingest time: {ingest_time:.1f}s")
    print(f"      Video duration: {duration_sec:.1f}s | FPS: {fps:.1f} | Resolution: {resolution}")

    # --- Run detection + tracking ---
    t1 = time.time()
    print("  [2] Running YOLO detection + tracking...")
    detector = YOLODetector(
        model_path=config.vision_model_name,
        confidence_threshold=config.detection_confidence_threshold,
        iou_threshold=config.detection_nms_iou_threshold,
        imgsz=config.detection_imgsz,
    )
    inference_service = DetectionInferenceService(
        repository=repo,
        detector=detector,
        annotated_dir=config.annotated_frames_dir,
        confidence_threshold=config.detection_confidence_threshold,
        iou_threshold=config.detection_nms_iou_threshold,
        enable_tracking=config.enable_object_tracking,
        tracker_config=config.tracker_config,
    )
    det_summary = inference_service.process_session(
        session_id=session_id,
        max_frames=50,
    )
    detection_time = time.time() - t1
    print(f"      Detection time: {detection_time:.1f}s")
    print(f"      Processed: {det_summary.frames_processed} frames")
    print(f"      Total detections: {sum(det_summary.class_counts.values())}")
    print(f"      Unique tracked objects: {det_summary.unique_tracked_objects}")
    print(f"      Tracking enabled: {det_summary.tracking_enabled}")

    # Gather raw stats from DB
    frames = repo.get_frames_by_session(session_id, limit=200)
    detections_all = []
    for frame in frames:
        dets = repo.get_detections_by_frame(frame.frame_id)
        detections_all.extend(dets)
    total_detections = len(detections_all)

    track_ids = set(d.track_id for d in detections_all if d.track_id is not None)
    untracked = sum(1 for d in detections_all if d.track_id is None)
    association_rate = (1 - untracked / total_detections) * 100 if total_detections > 0 else 0

    class_counts = {}
    for d in detections_all:
        class_counts[d.object_label] = class_counts.get(d.object_label, 0) + 1

    unique_by_class = {}
    for d in detections_all:
        if d.track_id is not None:
            if d.object_label not in unique_by_class:
                unique_by_class[d.object_label] = set()
            unique_by_class[d.object_label].add(d.track_id)
    unique_summary = {k: len(v) for k, v in unique_by_class.items()}

    print(f"      Detections by class: {class_counts}")
    print(f"      Unique objects by class: {unique_summary}")
    print(f"      Association rate: {association_rate:.1f}%")

    # --- Run event generation ---
    t2 = time.time()
    print("  [3] Generating security events...")
    zone_repo = FacilityZoneRepository(repo)
    zone_repo.seed_default_zones()
    restricted = zone_repo.get_restricted_zone_names(("High", "Critical"))
    rule_cfg = SecurityRuleConfig(
        restricted_zones=restricted or list(config.restricted_zones),
        person_confidence_threshold=config.detection_confidence_threshold,
        vehicle_confidence_threshold=config.detection_confidence_threshold,
        after_hours_confidence_threshold=config.detection_confidence_threshold,
        loitering_confidence_threshold=config.detection_confidence_threshold,
        operating_hours_start=config.operating_hours_start,
        operating_hours_end=config.operating_hours_end,
        operating_timezone=config.operating_timezone,
    )
    event_svc = EventGenerationService(db_repository=repo, rule_config=rule_cfg)
    ev_summary = event_svc.evaluate_session(session_id)
    event_time = time.time() - t2

    db_events = list(ev_summary.events)
    severity_counts = {}
    zone_counts = {}
    event_type_counts = {}
    for e in db_events:
        severity_counts[e.severity] = severity_counts.get(e.severity, 0) + 1
        zone_counts[e.zone] = zone_counts.get(e.zone, 0) + 1
        event_type_counts[e.event_type] = event_type_counts.get(e.event_type, 0) + 1

    print(f"      Event time: {event_time:.1f}s")
    print(f"      Total events: {len(db_events)}")
    print(f"      By severity: {severity_counts}")
    print(f"      By zone: {zone_counts}")
    print(f"      By type: {event_type_counts}")

    # --- Run VLM scene understanding ---
    t3 = time.time()
    print("  [4] Running Gemini VLM scene classification (max 4 frames)...")
    vlm_result = None
    vlm_time = 0
    scene_cats = {}
    try:
        vlm_provider = build_configured_vlm_provider(config)
        if vlm_provider is None:
            print("      No VLM provider configured — skipping")
        else:
            print(f"      VLM provider: {vlm_provider.provider_name} / {vlm_provider.model_name}")
            vlm_svc = FrameDescriptionService(repository=repo, provider=vlm_provider)
            vlm_result = vlm_svc.describe_session(
                session_id=session_id,
                sample_every_n=1,
                max_frames=4,
                force_rerun=True,  # always fresh for validation
            )
            vlm_time = time.time() - t3
            print(f"      VLM time: {vlm_time:.1f}s")
            print(f"      VLM frames processed: {vlm_result.succeeded_count}")
            print(f"      VLM cached/skipped: {vlm_result.cached_skipped}")
            print(f"      VLM failures: {vlm_result.failed_count}")
            print(f"      VLM disagreements: {vlm_result.disagreements}")

            # Get scene categories from DB
            frame_ids = [f.frame_id for f in frames[:8]]
            descriptions = repo.get_descriptions_for_frames(frame_ids)
            for desc in descriptions:
                cat = getattr(desc, "scene_category", "Unknown")
                scene_cats[cat] = scene_cats.get(cat, 0) + 1
            print(f"      Scene categories: {scene_cats}")

    except Exception as e:
        import traceback
        print(f"      VLM ERROR: {e}")
        traceback.print_exc()
        vlm_time = time.time() - t3

    # --- Full aggregation ---
    print("  [5] Computing full aggregation...")
    analytics_svc = SessionAnalyticsService(db_repository=repo)
    agg = analytics_svc.aggregate_session(session_id)

    if agg:
        print(f"\n  === AGGREGATION SUMMARY ===")
        print(f"      Total frames: {agg.total_frames}")
        print(f"      Total detections: {agg.total_frame_detections}")
        print(f"      Unique tracked objects: {agg.unique_tracked_objects}")
        print(f"      Untracked detections: {agg.untracked_detections}")
        print(f"      Tracking association: {agg.quality.tracking_association_pct:.1f}%")
        print(f"      Avg observations/track: {agg.quality.avg_observations_per_track:.1f}")
        print(f"      Short-lived tracks: {agg.quality.short_lived_tracks}")
        print(f"      Security events: {agg.security_events_count}")
        print(f"      Consolidated incidents: {agg.consolidated_incidents_count}")
        if agg.environment:
            env = agg.environment
            print(f"      Dominant scene: {env.dominant_scene}")
            print(f"      Classified frames: {env.classified_frames_count}")
            for s_name, s_count, s_pct in env.scene_breakdown:
                print(f"        {s_name}: {s_count} frames ({s_pct:.0f}%)")
        for cb in agg.class_breakdown:
            print(f"      [{cb.object_class}] detect={cb.frame_detections} unique={cb.unique_tracked_objects} untracked={cb.untracked_detections}")

    return {
        "filename": filename,
        "category": category,
        "interval_sec": interval,
        "session_id": session_id,
        "video_duration_sec": round(duration_sec, 1),
        "video_fps": round(fps, 1),
        "video_resolution": resolution,
        "sampled_frames": result.frames_extracted,
        "ingest_time_sec": round(ingest_time, 1),
        "detection_time_sec": round(detection_time, 1),
        "event_time_sec": round(event_time, 1),
        "vlm_time_sec": round(vlm_time, 1),
        "total_detections": total_detections,
        "unique_track_ids": len(track_ids),
        "untracked_detections": untracked,
        "association_rate_pct": round(association_rate, 1),
        "detections_by_class": class_counts,
        "unique_objects_by_class": unique_summary,
        "total_events": len(db_events),
        "events_by_severity": severity_counts,
        "events_by_zone": zone_counts,
        "events_by_type": event_type_counts,
        "vlm_frames_processed": vlm_result.succeeded_count if vlm_result else 0,
        "vlm_cached": vlm_result.cached_skipped if vlm_result else 0,
        "vlm_failures": vlm_result.failed_count if vlm_result else 0,
        "scene_categories": scene_cats,
        "agg_total_frames": agg.total_frames if agg else None,
        "agg_unique_tracked": agg.unique_tracked_objects if agg else None,
        "agg_untracked": agg.untracked_detections if agg else None,
        "agg_association_pct": round(agg.quality.tracking_association_pct, 1) if agg else None,
        "agg_avg_obs_per_track": round(agg.quality.avg_observations_per_track, 1) if agg else None,
        "agg_short_lived_tracks": agg.quality.short_lived_tracks if agg else None,
        "agg_security_events": agg.security_events_count if agg else None,
        "agg_consolidated_incidents": agg.consolidated_incidents_count if agg else None,
        "agg_dominant_scene": agg.environment.dominant_scene if agg and agg.environment else "N/A",
        "class_breakdown": [
            {
                "class": cb.object_class,
                "detections": cb.frame_detections,
                "unique": cb.unique_tracked_objects,
                "untracked": cb.untracked_detections,
            }
            for cb in (agg.class_breakdown if agg else [])
        ],
    }


def main():
    print("SkyGuard AI — End-to-End Validation")
    print(f"Config: DB={config.sqlite_db_path}")
    print(f"Config: Tracker={config.tracker_config}")
    print(f"Config: Tracking enabled={config.enable_object_tracking}")
    print(f"Config: Detection confidence={config.detection_confidence_threshold}")
    print(f"Config: Interval default={config.default_frame_interval_sec}")
    print(f"Config: VLM model={config.vlm_model}")
    print(f"Config: LLM model={config.llm_model}")

    uploads = list(config.uploaded_videos_dir.iterdir()) if config.uploaded_videos_dir.exists() else []
    print(f"Uploaded videos available: {len(uploads)}")
    print()

    for filename, category, interval in TEST_VIDEOS:
        try:
            result = analyze_video(filename, category, interval)
            RESULTS.append(result)
        except Exception as e:
            import traceback
            print(f"\nFATAL ERROR analyzing {filename}: {e}")
            traceback.print_exc()
            RESULTS.append({"filename": filename, "category": category, "error": str(e)})

    # Write JSON results
    out_path = PROJECT_ROOT / "scripts" / "validation_results.json"
    with open(out_path, "w") as f:
        json.dump(RESULTS, f, indent=2)

    print(f"\n{'='*60}")
    print("VALIDATION COMPLETE — SUMMARY TABLE")
    print(f"{'='*60}")
    headers = ["Video", "Frames", "Detections", "Unique Obj", "Assoc%", "Events", "Incidents", "Scene"]
    print(f"{'Video':<35} {'Frames':>6} {'Dets':>6} {'Uniq':>6} {'Assoc%':>7} {'Evts':>5} {'Inc':>4} Scene")
    print("-" * 100)
    for r in RESULTS:
        if "error" in r:
            print(f"{'ERROR: ' + r['filename']:<35}")
        else:
            name = r['filename'][:33]
            print(f"{name:<35} {r['sampled_frames']:>6} {r['total_detections']:>6} "
                  f"{r.get('agg_unique_tracked', '?'):>6} {r.get('agg_association_pct', '?'):>7} "
                  f"{r['total_events']:>5} {r.get('agg_consolidated_incidents', '?'):>4} "
                  f"{r.get('agg_dominant_scene', 'N/A')}")

    print(f"\nFull results saved to: {out_path}")


if __name__ == "__main__":
    main()
