"""Analyze Security Footage & 5-Tab Video Analysis Report for SkyGuard AI."""

from collections import Counter
from collections.abc import Mapping
import html
import logging
from pathlib import Path
from typing import Any

import streamlit as st

from src.config import AppConfig
from src.context.zone_repository import FacilityZoneRepository
from src.dashboard.theme import render_page_header, severity_badge_html, source_badge_html
from src.database.repository import SQLiteRepository
from src.events.models import EventFilterQuery, SecurityRuleConfig
from src.events.repository import SecurityEventRepository
from src.events.rules import consolidate_security_incidents
from src.events.service import EventGenerationService
from src.indexing.aggregation import SessionAnalyticsService
from src.summarization.summarizer import SQLitePatrolSummarizer
from src.telemetry.simulator import SIMULATED_ROUTES
from src.video.ingestion_service import VideoIngestionService
from src.video.processor import OpenCVVideoProcessor, VideoValidationError
from src.vision.annotator import annotate_frame_image
from src.vision.detector import (
    FAILED_DETECTION_STATUS,
    SECURITY_RELEVANT_CLASSES,
    DetectionResult,
)
from src.vision.inference_service import (
    DetectionBatchSummary,
    DetectionInferenceService,
    FrameInferenceProgress,
)
from src.vision.tracker import compute_session_tracking_analytics
from src.vision.vlm import FrameDescriptionService, build_configured_vlm_provider
from src.vision.yolo_detector import ModelLoadError, YOLODetector

logger = logging.getLogger(__name__)

_GENERIC_CLASS_ICONS: dict[str, str] = {
    "person": "🧑",
    "car": "🚗",
    "truck": "🚚",
    "bus": "🚌",
    "motorcycle": "🏍️",
    "bicycle": "🚲",
    "dog": "🐕",
    "cat": "🐈",
    "bird": "🐦",
}
_FALLBACK_CLASS_ICON = "📦"


@st.cache_resource(show_spinner="Loading detection model...")
def _load_cached_yolo_model(model_path: str):  # type: ignore[no-untyped-def]
    """Load YOLO weights once per model path and reuse across settings/frames."""
    base = YOLODetector(model_path=model_path)
    return base.load_model()


def build_dynamic_object_cards(
    class_counts: Mapping[str, int],
) -> list[dict[str, object]]:
    """Build dynamic UI card specs strictly from actual detected class counts."""
    cards: list[dict[str, object]] = []
    for label, count in sorted(class_counts.items(), key=lambda kv: (-kv[1], kv[0].lower())):
        if count <= 0:
            continue
        icon = _GENERIC_CLASS_ICONS.get(label.strip().lower(), _FALLBACK_CLASS_ICON)
        cards.append(
            {
                "label": label,
                "display_name": label.replace("_", " ").title(),
                "count": int(count),
                "icon": icon,
            }
        )
    return cards


def _render_dynamic_object_cards(
    container,  # type: ignore[no-untyped-def]
    class_counts: Mapping[str, int],
    total_frame_detections: int,
    tracking_enabled: bool = False,
    unique_tracked_objects: int = 0,
    is_running: bool = False,
) -> None:
    """Render a responsive grid of detected object cards inside `container`."""
    cards = build_dynamic_object_cards(class_counts)
    with container.container():
        st.subheader("Detected Objects")
        if tracking_enabled and unique_tracked_objects > 0:
            st.caption(
                f"Total detections: **{total_frame_detections}** · "
                f"Tracked objects: **{unique_tracked_objects}**"
            )
        else:
            st.caption(f"Total detections: **{total_frame_detections}**")

        if not cards:
            st.info(
                "Scanning frames for objects..."
                if is_running
                else "No objects detected above the confidence threshold."
            )
            return

        max_cols = 4
        for start in range(0, len(cards), max_cols):
            row_cards = cards[start : start + max_cols]
            cols = st.columns(min(len(row_cards), max_cols))
            for col, card in zip(cols, row_cards):
                col.metric(
                    label=f"{card['icon']} {card['display_name']}",
                    value=int(card["count"]),  # type: ignore[arg-type]
                )


def normalize_timeline_events(raw_events: Any) -> list[dict[str, str]]:
    """Safely normalize event records, tuples, or nested lists without fabricating fields."""
    if raw_events is None:
        return []

    if (
        isinstance(raw_events, tuple)
        and len(raw_events) == 2
        and isinstance(raw_events[0], (list, tuple))
        and isinstance(raw_events[1], int)
    ):
        raw_events = raw_events[0]

    flattened: list[Any] = []

    def _collect(item: Any) -> None:
        if item is None:
            return
        if isinstance(item, (list, tuple)):
            for sub in item:
                _collect(sub)
        else:
            flattened.append(item)

    _collect(raw_events)

    normalized: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    for ev in flattened:
        if isinstance(ev, Mapping):
            event_id = ev.get("event_id")
            severity = ev.get("severity")
            timestamp = ev.get("start_timestamp") or ev.get("timestamp")
            title = ev.get("title")
            explanation = ev.get("explanation") or ev.get("summary")
        else:
            event_id = getattr(ev, "event_id", None)
            severity = getattr(ev, "severity", None)
            timestamp = getattr(ev, "start_timestamp", None) or getattr(ev, "timestamp", None)
            title = getattr(ev, "title", None)
            explanation = getattr(ev, "explanation", None) or getattr(ev, "summary", None)

        if not (
            isinstance(severity, str)
            and severity.strip()
            and isinstance(timestamp, str)
            and timestamp.strip()
            and isinstance(title, str)
            and title.strip()
            and isinstance(explanation, str)
            and explanation.strip()
        ):
            logger.warning("Skipping malformed event record in Event Timeline: %r", ev)
            continue

        if isinstance(event_id, str) and event_id.strip():
            if event_id in seen_ids:
                continue
            seen_ids.add(event_id)

        normalized.append(
            {
                "event_id": str(event_id) if event_id is not None else "",
                "severity": severity.strip(),
                "timestamp": timestamp.strip(),
                "title": title.strip(),
                "explanation": explanation.strip(),
            }
        )

    return normalized


def build_gallery_items(
    repo: SQLiteRepository,
    session_id: str,
    min_confidence: float = 0.50,
    max_frames: int = 12,
    fallback_annotated_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Build Analyzed Frames gallery items from stored frames and detections (no YOLO re-run)."""
    frames = repo.get_frames_by_session(session_id, limit=max_frames)
    items: list[dict[str, Any]] = []
    for frame in frames:
        all_dets = repo.get_detections_by_frame(frame.frame_id)
        dets = [
            d
            for d in all_dets
            if not d.attributes.get("uncertain", False) and d.confidence >= min_confidence
        ]
        orig_path = Path(frame.image_path) if frame.image_path else None
        ann_path = Path(frame.annotated_image_path) if frame.annotated_image_path else None

        display_path: str | None = None
        if ann_path is not None and ann_path.is_file():
            display_path = str(ann_path)
        elif orig_path is not None and orig_path.is_file():
            if dets and fallback_annotated_dir is not None:
                target_ann = fallback_annotated_dir / session_id / orig_path.name
                det_results = [
                    DetectionResult(
                        label=d.object_label,
                        confidence=d.confidence,
                        bbox_xyxy=d.bbox,
                        class_id=d.class_id,
                        model_name=d.model_name,
                        track_id=d.track_id,
                    )
                    for d in dets
                ]
                annotate_frame_image(orig_path, target_ann, det_results)
                display_path = str(target_ann)
            else:
                display_path = str(orig_path)

        items.append(
            {
                "frame_id": frame.frame_id,
                "frame_number": frame.frame_number,
                "timestamp": frame.timestamp,
                "zone": frame.zone,
                "detection_count": len(dets),
                "detections": dets,
                "display_path": display_path,
                "image_available": display_path is not None,
            }
        )
    return items


def _render_analyzed_frames_gallery(
    repo: SQLiteRepository,
    config: AppConfig,
    session_id: str,
    min_confidence: float,
    filter_label: str | None = None,
    key_prefix: str = "frames",
) -> None:
    """Render the responsive Video Frames annotated gallery with pagination."""
    all_items = build_gallery_items(
        repo=repo,
        session_id=session_id,
        min_confidence=min_confidence,
        max_frames=500,
        fallback_annotated_dir=config.annotated_frames_dir,
    )
    if filter_label:
        target = filter_label.strip().lower()
        all_items = [
            it
            for it in all_items
            if any(d.object_label.strip().lower() == target for d in it["detections"])
        ]

    if not all_items:
        st.info("No frames match this selection.")
        return

    total_frames = len(all_items)
    total_dets = sum(int(it["detection_count"]) for it in all_items)
    page_size = 12
    show_all = False
    page_num = 1

    if total_frames > page_size:
        g1, g2 = st.columns([1.2, 2.8])
        with g1:
            show_all = st.checkbox(
                f"Show all {total_frames} frames",
                value=False,
                key=f"{key_prefix}_gal_all_{session_id}_{filter_label or 'all'}",
            )
        if not show_all:
            total_pages = max(1, (total_frames + page_size - 1) // page_size)
            with g2:
                page_num = int(
                    st.number_input(
                        f"Page (1 of {total_pages})",
                        min_value=1,
                        max_value=total_pages,
                        value=1,
                        step=1,
                        key=f"{key_prefix}_gal_page_{session_id}_{filter_label or 'all'}",
                    )
                )

    if show_all or total_frames <= page_size:
        gallery_items = all_items
    else:
        start_idx = (page_num - 1) * page_size
        gallery_items = all_items[start_idx : start_idx + page_size]

    shown_dets = sum(int(it["detection_count"]) for it in gallery_items)
    st.caption(
        f"Showing {len(gallery_items)} of {total_frames} frames ({shown_dets} of {total_dets} detections)"
    )
    gal_desc_map = repo.get_descriptions_for_frames([str(it["frame_id"]) for it in gallery_items])

    for start in range(0, len(gallery_items), 2):
        row_items = gallery_items[start : start + 2]
        cols = st.columns(2)
        for col, item in zip(cols, row_items):
            with col:
                if item["image_available"] and item["display_path"]:
                    st.image(item["display_path"], width="stretch")
                else:
                    st.warning("Frame image unavailable.")
                per_frame_cls = Counter(d.object_label.lower() for d in item["detections"])
                if per_frame_cls:
                    counts_str = ", ".join(
                        f"{cnt} {lbl}{'s' if cnt != 1 else ''}"
                        for lbl, cnt in sorted(per_frame_cls.items())
                    )
                    det_tags = ", ".join(
                        (
                            f"{d.object_label.replace('_', ' ').title()} #{d.track_id} · {d.confidence * 100:.0f}%"
                            if d.track_id is not None
                            else f"{d.object_label.replace('_', ' ').title()} · {d.confidence * 100:.0f}%"
                        )
                        for d in item["detections"]
                    )
                    st.markdown(
                        f"**Frame {item['frame_number']}** · `{item['timestamp']}`  \n"
                        f"**Current frame:** {counts_str}"
                    )
                    st.caption(det_tags)
                    if item["image_available"] and item["display_path"]:
                        with st.expander("View Larger", expanded=False):
                            st.image(item["display_path"], width=900)
                else:
                    st.markdown(
                        f"**Frame {item['frame_number']}** · `{item['timestamp']}`  \n"
                        f"Current frame: 0 objects"
                    )
                if item["detection_count"] == 0:
                    st.caption("No objects detected in this frame.")
                f_desc = gal_desc_map.get(str(item["frame_id"]))
                if f_desc is not None and f_desc.processing_status == "completed":
                    conf_pct = f" ({f_desc.scene_confidence * 100:.0f}%)" if f_desc.scene_confidence > 0 else ""
                    st.caption(f"AI Scene: **{f_desc.scene_category}{conf_pct}** — {f_desc.description}")


def _render_video_report_tabs(
    repo: SQLiteRepository,
    config: AppConfig,
    session_id: str,
) -> None:
    """Render the 5-tab Video Analysis Report for a completed session."""
    session = repo.get_session(session_id)
    if session is None:
        return

    st.divider()
    st.subheader(session.name)
    st.caption(
        f"Analyzed: {session.started_at.replace('T', ' ').replace('Z', ' UTC')[:19]} · "
        f"Status: {session.status.title()}"
    )

    all_frames = repo.get_frames_by_session(session_id, limit=500)
    sess_agg = SessionAnalyticsService(repo).aggregate_session(session_id)
    class_counts = (
        {cb.object_class: cb.frame_detections for cb in sess_agg.class_breakdown}
        if sess_agg is not None
        else {}
    )
    unique_total = sess_agg.unique_tracked_objects if sess_agg is not None else 0
    frame_det_total = sess_agg.total_frame_detections if sess_agg is not None else 0
    untracked_det_count = sess_agg.untracked_detections if sess_agg is not None else 0

    events, _ = SecurityEventRepository(repo).list_events(
        EventFilterQuery(session_id=session_id, limit=200)
    )
    incidents = consolidate_security_incidents(events)
    patrol_summary = SQLitePatrolSummarizer(repo).summarize_patrol(session_id)

    tab_overview, tab_objects, tab_timeline, tab_evidence = st.tabs(
        ["Overview", "Objects", "Timeline", "Evidence"]
    )

    with tab_overview:
        video_candidate = next(
            (
                p
                for p in (config.uploaded_videos_dir.glob("*") if config.uploaded_videos_dir.exists() else [])
                if p.is_file() and p.name in session.name
            ),
            None,
        )
        if video_candidate is not None:
            ov_vid, ov_sum = st.columns([1.1, 1.4])
            with ov_vid:
                st.video(str(video_candidate))
            with ov_sum:
                st.info(patrol_summary.overview)
        else:
            st.info(patrol_summary.overview)

        o1, o2, o3, o4 = st.columns(4)
        o1.metric("Unique Tracked Objects", unique_total)
        o2.metric("Total Frame Detections", frame_det_total)
        o3.metric("Untracked Detections", untracked_det_count)
        o4.metric("Security Incidents", len(incidents))
        if sess_agg is not None:
            st.caption(
                f"Tracking quality: **{sess_agg.quality.tracking_association_pct:.1f}%** association rate · "
                f"**{sess_agg.quality.avg_observations_per_track:.2f}** avg observations per track. "
                "Frame detections count an object each time it appears in a processed frame. "
                "Unique tracked objects attempt to count the same object once across multiple frames."
            )
            env = sess_agg.environment
            if env is not None and env.classified_frames_count > 0:
                st.markdown("**Environment Overview**")
                st.write(env.environment_summary_text)
                if env.classified_frames_count >= 2 and env.scene_breakdown:
                    env_cols = st.columns(min(4, len(env.scene_breakdown)))
                    for col, (cat, cnt, pct) in zip(env_cols, env.scene_breakdown[:4]):
                        col.metric(cat, f"{pct:.0f}%", f"{cnt} frame{'s' if cnt != 1 else ''}")

    with tab_timeline:
        env = sess_agg.environment if sess_agg is not None else None
        if env is not None and env.scene_timeline:
            st.markdown("**Scene Timeline**")
            for st_entry in env.scene_timeline:
                conf_str = f" ({st_entry.scene_confidence * 100:.0f}%)" if st_entry.scene_confidence > 0 else ""
                st.caption(
                    f"Frame {st_entry.frame_number} · `{st_entry.timestamp}` — "
                    f"**{st_entry.scene_category}{conf_str}**: {st_entry.description}"
                )
            st.divider()

        if not incidents:
            st.info("No security incidents detected in the analyzed footage.")
        else:
            inc_desc_map = repo.get_descriptions_for_frames(
                [inc.frame_ids[0] for inc in incidents if inc.frame_ids]
            )
            events_by_id = {e.event_id: e for e in events}
            for inc in incidents:
                primary_ev = events_by_id.get(inc.source_event_ids[0]) if inc.source_event_ids else None
                is_real_zone = (
                    primary_ev is not None
                    and primary_ev.zone_source == "Real"
                    and inc.zone.strip().lower() not in ("unknown location", "unknown / not configured", "unmapped area")
                )
                zone_display = inc.zone if is_real_zone else "Unknown / Not Confirmed"
                srec = inc_desc_map.get(inc.frame_ids[0]) if inc.frame_ids else None
                scene_cat = (
                    srec.scene_category
                    if srec is not None and srec.processing_status == "completed"
                    else "Unknown"
                )
                plain_title = (
                    f"{inc.object_class.title()} detected in {scene_cat} environment"
                    if scene_cat != "Unknown"
                    else (
                        f"{inc.object_class.title()} detected in {inc.zone}"
                        if is_real_zone
                        else f"{inc.object_class.title()} detected"
                    )
                )
                rules_txt = ", ".join(r.replace("_", " ").title() for r in inc.rule_categories)
                st.markdown(
                    f"""
                    <div class="sg-card">
                        <div style="margin-bottom:0.35rem;">
                            {severity_badge_html(inc.severity)}
                            <span class="sg-card-meta" style="float:right;">{html.escape(inc.first_seen.replace('T', ' ').replace('Z', ' UTC')[:19])}</span>
                        </div>
                        <div class="sg-card-title">{html.escape(plain_title)}</div>
                        <div class="sg-card-meta">
                            Scene: {html.escape(scene_cat)} &bull;
                            Configured zone: {html.escape(zone_display)} &bull;
                            Object: {html.escape(inc.object_class.title())} &bull;
                            Occurrences: {inc.occurrence_count} &bull;
                            Condition: {html.escape(rules_txt)}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if inc.frame_ids:
                    with st.expander("View Evidence", expanded=False):
                        fr = repo.get_frame_by_id(inc.frame_ids[0])
                        img_p = (fr.annotated_image_path or fr.image_path) if fr else None
                        if img_p and Path(img_p).is_file():
                            st.image(img_p, width="stretch")
                        else:
                            st.caption("Evidence image unavailable.")

    with tab_evidence:
        active_conf = float(
            st.session_state.get("last_conf_threshold", config.detection_confidence_threshold)
        )
        _render_analyzed_frames_gallery(
            repo=repo,
            config=config,
            session_id=session_id,
            min_confidence=active_conf,
        )

    with tab_objects:
        if sess_agg is None or not sess_agg.class_breakdown:
            st.info("No objects were detected in this video.")
        else:
            oc1, oc2, oc3 = st.columns(3)
            oc1.metric("Unique Tracked Objects", unique_total)
            oc2.metric("Total Frame Detections", frame_det_total)
            oc3.metric("Untracked Detections", untracked_det_count)
            st.caption(
                "Frame detections count objects each time they appear in a processed frame. "
                "Unique tracked objects attempt to count the same object once across multiple frames."
            )

            count_mode = st.radio(
                "Count Mode",
                options=["Unique Objects", "Frame Detections"],
                horizontal=True,
                index=0,
                key=f"obj_count_mode_{session_id}",
            )
            cls_items = sess_agg.class_breakdown
            for start in range(0, len(cls_items), 3):
                c_cols = st.columns(min(3, len(cls_items) - start))
                for col, cb in zip(c_cols, cls_items[start : start + 3]):
                    icon = _GENERIC_CLASS_ICONS.get(
                        cb.object_class.strip().lower(), _FALLBACK_CLASS_ICON
                    )
                    title = cb.object_class.replace("_", " ").title()
                    primary_val = (
                        cb.unique_tracked_objects
                        if count_mode == "Unique Objects"
                        else cb.frame_detections
                    )
                    col.metric(f"{icon} {title}", primary_val)
                    col.caption(
                        f"{cb.unique_tracked_objects} unique · "
                        f"{cb.frame_detections} detections · "
                        f"{cb.untracked_detections} untracked"
                    )

            if sess_agg.tracks:
                st.divider()
                st.subheader("Tracked Objects")
                st.dataframe(
                    [
                        {
                            "Object": f"{tr.object_label.replace('_', ' ').title()} #{tr.track_id}",
                            "Class": tr.object_label.replace("_", " ").title(),
                            "Track ID": f"#{tr.track_id}",
                            "First Seen": tr.first_seen.replace("T", " ").replace("Z", "")[:19],
                            "Last Seen": tr.last_seen.replace("T", " ").replace("Z", "")[:19],
                            "Observations": tr.frame_count,
                            "Average Confidence": f"{tr.avg_confidence * 100:.0f}%",
                        }
                        for tr in sess_agg.tracks
                    ],
                    width="stretch",
                    hide_index=True,
                )

                st.subheader("Object Track History")
                track_options = {
                    f"{tr.object_label.replace('_', ' ').title()} #{tr.track_id} ({tr.frame_count} frame{'s' if tr.frame_count != 1 else ''})": tr
                    for tr in sess_agg.tracks
                }
                selected_track_label = st.selectbox(
                    "Inspect tracked object history",
                    options=list(track_options.keys()),
                    key=f"track_hist_sel_{session_id}",
                )
                sel_tr = track_options[selected_track_label]
                st.markdown(
                    f"**{sel_tr.object_label.replace('_', ' ').title()} #{sel_tr.track_id}**  \n"
                    f"**First detected:** `{sel_tr.first_seen}`  \n"
                    f"**Last detected:** `{sel_tr.last_seen}`  \n"
                    f"**Observed in:** {sel_tr.frame_count} sampled frame{'s' if sel_tr.frame_count != 1 else ''}  \n"
                    f"**Confidence (min / avg / max):** {sel_tr.min_confidence * 100:.0f}% / {sel_tr.avg_confidence * 100:.0f}% / {sel_tr.max_confidence * 100:.0f}%  \n"
                    f"**Track history:** {' → '.join(f'Frame {fn}' for fn in sel_tr.frame_numbers)}"
                )
                st.caption(
                    "Observed in sampled frames only; continuous observation between sampled frames is not claimed. "
                    "Track IDs represent temporary within-session associations and do not establish permanent real-world identity."
                )
                tracked_pairs = repo.get_tracked_detections_by_session(session_id)
                tr_frames = [
                    (fr, det)
                    for fr, det in tracked_pairs
                    if det.track_id == sel_tr.track_id
                ]
                for row_start in range(0, min(len(tr_frames), 8), 2):
                    t_cols = st.columns(2)
                    for col, (fr, det) in zip(t_cols, tr_frames[row_start : row_start + 2]):
                        with col:
                            img_p = (
                                fr.annotated_image_path
                                if fr.annotated_image_path and Path(fr.annotated_image_path).is_file()
                                else fr.image_path
                            )
                            if img_p and Path(img_p).is_file():
                                st.image(img_p, width="stretch")
                            st.caption(
                                f"Frame {fr.frame_number} · {fr.timestamp} · "
                                f"{det.object_label.replace('_', ' ').title()} #{det.track_id} · {det.confidence * 100:.0f}%"
                            )

            st.divider()
            chosen_cat = st.selectbox(
                "Filter frames by object category",
                options=["All", *sorted(class_counts.keys())],
                key=f"obj_tab_sel_{session_id}",
            )
            _render_analyzed_frames_gallery(
                repo=repo,
                config=config,
                session_id=session_id,
                min_confidence=float(config.detection_confidence_threshold),
                filter_label=None if chosen_cat == "All" else chosen_cat,
                key_prefix="obj",
            )

    with st.expander("Advanced Details", expanded=False):
        last_sum = st.session_state.get("last_detection_summary")
        if last_sum is not None and last_sum.session_id == session_id:
            fps_val = (
                last_sum.frames_processed / last_sum.duration_sec
                if last_sum.duration_sec > 0
                else 0.0
            )
            st.caption(
                f"Model: `{last_sum.model_name}` · Tracker: `{config.tracker_config}` · "
                f"Confidence: `{st.session_state.get('last_conf_threshold', config.detection_confidence_threshold):.2f}` · "
                f"Frame Interval: `{config.default_frame_interval_sec:.1f}s` · "
                f"Duration: `{last_sum.duration_sec:.2f}s` ({fps_val:.1f} fps)"
            )
        if sess_agg is not None:
            q = sess_agg.quality
            tq1, tq2, tq3, tq4 = st.columns(4)
            tq1.metric("Association Rate", f"{q.tracking_association_pct:.1f}%")
            tq2.metric("Tracked Detections", q.tracked_detections)
            tq3.metric("Untracked Detections", q.untracked_detections)
            tq4.metric("Track Fragmentation", q.track_fragmentation)

        vlm_map = repo.get_descriptions_for_frames([f.frame_id for f in all_frames])
        completed_vlm = [
            (f, vlm_map[f.frame_id])
            for f in all_frames
            if f.frame_id in vlm_map and vlm_map[f.frame_id].processing_status == "completed"
        ]
        st.markdown(f"**AI Frame Descriptions:** {len(completed_vlm)} of {len(all_frames)} frames described")
        for fr, vrec in completed_vlm:
            st.caption(f"Frame #{fr.frame_number} ({vrec.provider}/{vrec.model_name}): {vrec.description}")

        if st.button("Re-analyze with Current Tracker", key=f"reanalyze_{session_id}"):
            with st.spinner("Re-running detection, tracking, and security rules..."):
                det_re = YOLODetector(
                    model_path=config.vision_model_name,
                    confidence_threshold=config.detection_confidence_threshold,
                    iou_threshold=config.detection_nms_iou_threshold,
                    agnostic_nms=True,
                    imgsz=config.detection_imgsz,
                    allowed_classes=SECURITY_RELEVANT_CLASSES,
                )
                inf_re = DetectionInferenceService(
                    repository=repo,
                    detector=det_re,
                    annotated_dir=config.annotated_frames_dir,
                    confidence_threshold=config.detection_confidence_threshold,
                    allowed_classes=SECURITY_RELEVANT_CLASSES,
                    iou_threshold=config.detection_nms_iou_threshold,
                    enable_tracking=True,
                    tracker_config=config.tracker_config,
                )
                inf_re.process_session(
                    session_id=session_id,
                    statuses=("completed", "pending_detection", "failed_detection"),
                )
                zone_repo_re = FacilityZoneRepository(repo)
                zone_repo_re.seed_default_zones()
                restricted_re = zone_repo_re.get_restricted_zone_names(("High", "Critical"))
                rule_cfg_re = SecurityRuleConfig(
                    restricted_zones=restricted_re or config.restricted_zones,
                    person_confidence_threshold=config.detection_confidence_threshold,
                    vehicle_confidence_threshold=config.detection_confidence_threshold,
                    after_hours_confidence_threshold=config.detection_confidence_threshold,
                    loitering_confidence_threshold=config.detection_confidence_threshold,
                    operating_hours_start=config.operating_hours_start,
                    operating_hours_end=config.operating_hours_end,
                    operating_timezone=config.operating_timezone,
                )
                EventGenerationService(repo, rule_cfg_re).evaluate_session(session_id)
            st.success("Session re-analyzed with current tracker.")
            st.rerun()


def render_video_ingestion_view(config: AppConfig) -> None:
    """Render the clean Analyze Drone Footage & Video Report page."""
    render_page_header(
        "Analyze Drone Footage",
        "Upload a video to detect objects, track movement, and identify potential security incidents.",
    )

    repo = SQLiteRepository(config.sqlite_db_path)
    repo.initialize()
    processor = OpenCVVideoProcessor(max_video_size_mb=config.max_video_size_mb)
    ingestion_service = VideoIngestionService(
        repository=repo, config=config, processor=processor
    )

    uploaded_file = st.file_uploader(
        "Choose Video — drag and drop a patrol video (MP4, MOV, AVI)",
        type=["mp4", "mov", "avi"],
        help=f"Maximum upload size: {config.max_video_size_mb} MB.",
    )

    # Sensible defaults hidden inside collapsed Advanced Settings
    vlm_provider = build_configured_vlm_provider(config)
    interval_sec = float(config.default_frame_interval_sec)
    model_path = config.vision_model_name
    conf_threshold = float(config.detection_confidence_threshold)
    iou_threshold = float(config.detection_nms_iou_threshold)
    imgsz = int(config.detection_imgsz)
    agnostic_nms = True
    enable_tracking = bool(config.enable_object_tracking)
    tracker_choice = config.tracker_config
    filter_classes = True
    selected_classes = SECURITY_RELEVANT_CLASSES
    run_vlm_after = vlm_provider is not None
    route_id = "unmapped"
    dup_choice = "replace"

    with st.expander("Advanced Settings", expanded=False):
        a1, a2, a3 = st.columns(3)
        with a1:
            interval_options = [0.2, 0.5, 1.0, 2.0, 5.0]
            interval_idx = (
                interval_options.index(config.default_frame_interval_sec)
                if config.default_frame_interval_sec in interval_options
                else 1
            )
            interval_sec = float(
                st.selectbox("Sampling Interval (sec)", options=interval_options, index=interval_idx)
            )
            model_options = ["yolov8s.pt", "yolov8m.pt", "yolov8n.pt", "Custom path..."]
            def_idx = model_options.index(config.vision_model_name) if config.vision_model_name in model_options else 0
            model_choice = st.selectbox("Detection Model", options=model_options, index=def_idx)
            model_path = (
                st.text_input("Custom .pt Path", value=config.vision_model_name)
                if model_choice == "Custom path..."
                else model_choice
            )
        with a2:
            conf_threshold = st.slider(
                "Detection Confidence",
                0.10,
                0.95,
                float(config.detection_confidence_threshold),
                0.05,
            )
            res_options = [640, 800, 960]
            res_idx = res_options.index(config.detection_imgsz) if config.detection_imgsz in res_options else 1
            imgsz = int(st.selectbox("Image Size (px)", options=res_options, index=res_idx))
        with a3:
            enable_tracking = st.checkbox(
                "Enable Object Tracking",
                value=bool(config.enable_object_tracking),
            )
            tracker_options = ["botsort.yaml", "bytetrack.yaml"]
            trk_idx = tracker_options.index(config.tracker_config) if config.tracker_config in tracker_options else 0
            tracker_choice = st.selectbox(
                "Tracker Algorithm",
                options=tracker_options,
                index=trk_idx,
            )
            run_vlm_after = st.checkbox(
                "Generate AI Visual Descriptions",
                value=(vlm_provider is not None),
                disabled=(vlm_provider is None),
            )
            route_id = st.selectbox(
                "Simulated Flight Route",
                options=list(SIMULATED_ROUTES.keys()),
                format_func=lambda rid: SIMULATED_ROUTES[rid].name,
            )
        chosen = st.multiselect(
            "Security Classes",
            options=list(SECURITY_RELEVANT_CLASSES),
            default=list(SECURITY_RELEVANT_CLASSES),
        )
        selected_classes = tuple(chosen) if chosen else SECURITY_RELEVANT_CLASSES

    if uploaded_file is not None:
        upload_dir = config.uploaded_videos_dir
        upload_dir.mkdir(parents=True, exist_ok=True)
        safe_name = Path(uploaded_file.name).name
        staged_path = upload_dir / safe_name
        staged_path.write_bytes(uploaded_file.getbuffer())

        try:
            meta = processor.extract_metadata(staged_path)
            p1, p2 = st.columns([1.4, 1.0])
            with p1:
                st.video(str(staged_path))
            with p2:
                size_mb = staged_path.stat().st_size / (1024 * 1024)
                st.markdown(f"**{safe_name}**")
                st.caption(
                    f"File size: **{size_mb:.1f} MB**  \n"
                    f"Duration: **{meta.duration_sec:.1f}s**  \n"
                    f"Resolution: **{meta.width} × {meta.height}**"
                )
                start_clicked = st.button("Start Analysis", type="primary", width="stretch")
        except VideoValidationError as exc:
            st.error(f"Invalid video file: {exc}")
            return

        if start_clicked:
            progress_bar = st.progress(0, text="Analyzing video... Extracting video frames")
            live_status_ph = st.empty()
            live_cards_ph = st.empty()

            result = ingestion_service.ingest_video(
                video_path=staged_path,
                interval_sec=interval_sec,
                route_id=route_id,
                drone_id="DRONE-SIM-01",
                duplicate_strategy=dup_choice,  # type: ignore[arg-type]
            )
            if result.status == "failed":
                st.error(f"Analysis failed: {result.error_message}")
                return

            st.session_state["last_ingested_session_id"] = result.session_id
            st.session_state["last_conf_threshold"] = conf_threshold
            st.session_state["last_iou_threshold"] = iou_threshold
            st.session_state["last_imgsz"] = imgsz

            try:
                cached_model = _load_cached_yolo_model(model_path)
                detector = YOLODetector(
                    model_path=model_path,
                    confidence_threshold=conf_threshold,
                    iou_threshold=iou_threshold,
                    agnostic_nms=agnostic_nms,
                    imgsz=imgsz,
                    allowed_classes=selected_classes if filter_classes else None,
                )
                detector._model = cached_model
            except ModelLoadError as exc:
                st.error(f"Could not load detection model: {exc}")
                return

            def _on_frame_progress(prog: FrameInferenceProgress) -> None:
                pct = min(85, 15 + int((prog.current_index / max(1, prog.total_frames)) * 70))
                progress_bar.progress(
                    pct,
                    text=f"Analyzing video... Detecting objects (frame {prog.current_index} / {prog.total_frames})",
                )
                live_status_ph.caption(
                    f"Frame #{prog.frame_number} · `{prog.timestamp}`"
                )
                _render_dynamic_object_cards(
                    live_cards_ph,
                    class_counts=prog.cumulative_class_counts,
                    total_frame_detections=prog.cumulative_total_detections,
                    tracking_enabled=prog.tracking_enabled,
                    unique_tracked_objects=prog.unique_tracked_objects,
                    is_running=(prog.current_index < prog.total_frames),
                )

            inference_service = DetectionInferenceService(
                repository=repo,
                detector=detector,
                annotated_dir=config.annotated_frames_dir,
                confidence_threshold=conf_threshold,
                allowed_classes=selected_classes if filter_classes else None,
                iou_threshold=iou_threshold,
                enable_tracking=enable_tracking,
                tracker_config=tracker_choice,
            )
            summary = inference_service.process_session(
                session_id=result.session_id,
                max_frames=config.max_detection_frames,
                frame_callback=_on_frame_progress,
            )
            st.session_state["last_detection_summary"] = summary

            progress_bar.progress(90, text="Analyzing video... Analyzing security activity")
            zone_repo = FacilityZoneRepository(repo)
            zone_repo.seed_default_zones()
            restricted = zone_repo.get_restricted_zone_names(("High", "Critical"))
            rule_cfg = SecurityRuleConfig(
                restricted_zones=restricted or config.restricted_zones,
                person_confidence_threshold=conf_threshold,
                vehicle_confidence_threshold=conf_threshold,
                after_hours_confidence_threshold=conf_threshold,
                loitering_confidence_threshold=conf_threshold,
                operating_hours_start=config.operating_hours_start,
                operating_hours_end=config.operating_hours_end,
                operating_timezone=config.operating_timezone,
            )
            ev_summary = EventGenerationService(repo, rule_cfg).evaluate_session(result.session_id)

            if run_vlm_after and vlm_provider is not None:
                progress_bar.progress(95, text="Analyzing video... Classifying scenes & generating report")
                FrameDescriptionService(repo, vlm_provider).describe_session(
                    session_id=result.session_id,
                    sample_every_n=config.vlm_sample_every_n,
                    max_frames=min(config.vlm_max_frames, 6),
                    force_rerun=False,
                    deduplicate_similar_frames=True,
                )

            progress_bar.progress(100, text="Analysis Complete")
            st.success("Analysis Complete")
            c_m1, c_m2, c_m3, c_m4 = st.columns(4)
            c_m1.metric("Objects Detected", sum(summary.class_counts.values()))
            c_m2.metric("Security Incidents", len(consolidate_security_incidents(list(ev_summary.events))))
            c_m3.metric("Alerts", ev_summary.events_inserted)
            c_m4.metric("Duration", f"{summary.duration_sec:.1f}s")

            b1, b2, b3 = st.columns(3)
            b1.button("View Full Report", key="post_view_report", type="primary", width="stretch")
            if b2.button("View Security Activity", key="post_view_events", width="stretch"):
                st.session_state["current_page"] = "Security Activity"
                st.rerun()
            if b3.button("Analyze Another Video", key="post_analyze_another", width="stretch"):
                st.session_state.pop("last_ingested_session_id", None)
                st.rerun()

    sessions = repo.list_sessions()
    if sessions:
        session_ids = [s.session_id for s in sessions]
        default_sid = st.session_state.get("last_ingested_session_id", session_ids[0])
        if default_sid not in session_ids:
            default_sid = session_ids[0]
        if len(sessions) > 1:
            selected_sid = st.selectbox(
                "Analyzed Video",
                options=session_ids,
                index=session_ids.index(default_sid),
                format_func=lambda sid: next(
                    (f"{s.name}" for s in sessions if s.session_id == sid),
                    sid,
                ),
            )
        else:
            selected_sid = session_ids[0]
        st.session_state["last_ingested_session_id"] = selected_sid
        _render_video_report_tabs(repo, config, selected_sid)

    st.divider()
    with st.expander("Manage Analysis Data — Delete All Analyses", expanded=False):
        cur_sessions = repo.list_sessions()
        cur_frames, cur_dets = repo.count_frames_and_detections()
        cur_events, _ = SecurityEventRepository(repo).list_events(
            EventFilterQuery(limit=200, offset=0)
        )
        st.warning(
            "**Permanent Cleanup:** This will permanently delete all analysis history "
            f"(**{len(cur_sessions)}** session(s), **{cur_frames}** frame(s), "
            f"**{cur_dets}** detection(s), and **{len(cur_events)}** security event(s)) "
            "along with generated frame/annotated images.\n\n"
            "**Preserved:** Original uploaded videos in `data/uploads/`, all Facility Zones, "
            "model weights, and application settings."
        )
        confirm_text = st.text_input(
            "Type DELETE ALL ANALYSES to confirm permanent cleanup",
            key="confirm_delete_all_analyses_input",
        )
        if st.button(
            "Delete All Analyses",
            type="secondary",
            disabled=(confirm_text.strip() != "DELETE ALL ANALYSES"),
            key="btn_delete_all_analyses",
        ):
            cleanup_res = repo.delete_all_analyses(
                extracted_frames_dir=config.extracted_frames_dir,
                annotated_frames_dir=config.annotated_frames_dir,
            )
            for key in (
                "last_ingested_session_id",
                "last_video_summary",
                "last_detection_summary",
                "last_class_counts",
                "last_conf_threshold",
                "last_iou_threshold",
                "last_imgsz",
                "last_agnostic_nms",
                "last_model_path",
                "rendered_live_cards_this_run",
            ):
                st.session_state.pop(key, None)
            st.success(
                f"Deleted {cleanup_res['sessions_deleted']} session(s), "
                f"{cleanup_res['frames_deleted']} frame(s), "
                f"{cleanup_res['detections_deleted']} detection(s), "
                f"{cleanup_res['events_deleted']} event(s), and "
                f"{cleanup_res['files_deleted']} generated file(s). "
                f"SQLite integrity: `{cleanup_res['integrity_check']}`."
            )
            st.rerun()
