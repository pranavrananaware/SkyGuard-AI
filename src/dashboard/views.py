"""Primary Dashboard (Security Overview) and Settings views for SkyGuard AI."""

import html
from pathlib import Path

import streamlit as st

from src.config import AppConfig
from src.context.zone_repository import FacilityZoneRepository
from src.dashboard.theme import render_page_header, severity_badge_html
from src.database.repository import SQLiteRepository
from src.events.models import EventFilterQuery
from src.events.repository import SecurityEventRepository
from src.events.rules import consolidate_security_incidents
from src.indexing.aggregation import SessionAnalyticsService


def _go(page: str) -> None:
    st.session_state["current_page"] = page
    st.rerun()


def _format_ts(ts: str) -> str:
    if not ts:
        return "Unknown"
    return ts.replace("T", " ").replace("Z", " UTC")[:19]


def _render_primary_action_cards() -> None:
    """Render the 4 clickable primary action cards on the Dashboard."""
    actions: tuple[tuple[str, str, str, str, str, str], ...] = (
        (
            "Analyze New Video",
            "Upload drone footage and analyze objects, activity, and security events.",
            "Analyze Video",
            "Analyze Video",
            "primary",
            "qa_analyze",
        ),
        (
            "Security Activity",
            "Review incidents and investigate detected activity.",
            "View Activity",
            "Security Activity",
            "secondary",
            "qa_activity",
        ),
        (
            "Search",
            "Find people, vehicles, objects, frames, or events.",
            "Search Records",
            "Search",
            "secondary",
            "qa_search",
        ),
        (
            "AI Security Analyst",
            "Ask questions about analyzed footage and security events.",
            "Ask AI Analyst",
            "AI Security Analyst",
            "secondary",
            "qa_analyst",
        ),
    )

    cols = st.columns(4)
    for col, (title, desc, btn_label, target, btn_type, key) in zip(cols, actions):
        with col:
            with st.container(border=True):
                st.markdown(f"**{title}**")
                st.caption(desc)
                if st.button(
                    btn_label,
                    key=key,
                    type=btn_type,
                    width="stretch",
                ):
                    _go(target)


def render_overview_view(config: AppConfig) -> None:
    """Render the clean SaaS Security Overview Dashboard."""
    db_ok = True
    try:
        db_repo = SQLiteRepository(config.sqlite_db_path)
        db_repo.initialize()
        FacilityZoneRepository(db_repo).seed_default_zones()
        event_repo = SecurityEventRepository(db_repo)
        global_agg = SessionAnalyticsService(db_repo, event_repo).aggregate_sessions()
        all_events, _ = event_repo.list_events(EventFilterQuery(limit=200, offset=0))
        incidents = consolidate_security_incidents(all_events)
        events_by_id = {e.event_id: e for e in all_events}
    except Exception:
        db_ok = False
        global_agg = None
        incidents = []
        events_by_id = {}

    processing_count = (
        sum(
            1
            for sa in global_agg.sessions
            if sa.status.strip().lower() in ("active", "processing")
        )
        if global_agg is not None
        else 0
    )

    if not db_ok:
        status_label, status_bg, status_color = "Unavailable", "#FEE2E2", "#DC2626"
    elif processing_count > 0:
        status_label, status_bg, status_color = "Processing", "#FEF3C7", "#CA8A04"
    else:
        status_label, status_bg, status_color = "Ready", "#DCFCE7", "#16A34A"

    h_left, h_right = st.columns([3.5, 1.2])
    with h_left:
        render_page_header(
            "Security Overview",
            "Monitor drone footage, review security activity, and analyze potential incidents.",
        )
    with h_right:
        st.markdown(
            f"""
            <div style="text-align:right; padding-top:0.75rem;">
                <span style="display:inline-block; background:{status_bg}; color:{status_color};
                             border:1px solid #E2E8F0; border-radius:999px;
                             padding:0.35rem 0.9rem; font-size:0.84rem; font-weight:600;">
                    &bull; {status_label}
                </span>
            </div>
            """,
            unsafe_allow_html=True,
        )

    _render_primary_action_cards()
    st.divider()

    if not db_ok or global_agg is None:
        st.error("Database is currently unavailable. Check database configuration in Settings.")
        return

    # Maximum 4 simple KPIs
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Videos Analyzed", global_agg.videos_analyzed)
    m2.metric("Unique Tracked Objects", global_agg.unique_tracked_objects)
    m3.metric("Security Incidents", global_agg.consolidated_incidents_count)
    m4.metric("Videos Processing", processing_count)

    if global_agg.videos_analyzed > 0:
        st.caption(
            f"Secondary counts: {global_agg.total_frame_detections} total frame detections · "
            f"{global_agg.untracked_detections} untracked detections. "
            "Unique tracked objects attempt to count the same object once across multiple frames."
        )

    st.divider()

    if global_agg.videos_analyzed == 0:
        st.info("Upload your first drone video to start monitoring activity.")
        if st.button("Analyze Video", key="dash_empty_analyze", type="primary"):
            _go("Analyze Video")
        return

    left_col, right_col = st.columns([1, 1], gap="large")

    with left_col:
        st.subheader("Recent Videos")
        for idx, sa in enumerate(global_agg.sessions[:4]):
            frames = db_repo.get_frames_by_session(sa.session_id, limit=50)
            thumb = next(
                (
                    f.annotated_image_path or f.image_path
                    for f in frames
                    if (f.annotated_image_path and Path(f.annotated_image_path).is_file())
                    or (f.image_path and Path(f.image_path).is_file())
                ),
                None,
            )
            with st.container(border=True):
                c_img, c_meta = st.columns([1, 2])
                with c_img:
                    if thumb:
                        st.image(thumb, width="stretch")
                    else:
                        st.caption("No preview")
                with c_meta:
                    st.markdown(f"**{sa.session_name}**")
                    st.caption(
                        f"Analyzed: {_format_ts(sa.started_at)}  \n"
                        f"Unique objects: **{sa.unique_tracked_objects}** · "
                        f"Incidents: **{sa.consolidated_incidents_count}** · "
                        f"Status: {sa.status.title()}"
                    )
                    if st.button("Open Video Report", key=f"dash_open_sess_{idx}"):
                        st.session_state["last_ingested_session_id"] = sa.session_id
                        _go("Analyze Video")

    with right_col:
        st.subheader("Recent Security Activity")
        if not incidents:
            st.info("No security incidents detected in the analyzed footage.")
        else:
            desc_map = db_repo.get_descriptions_for_frames(
                [inc.frame_ids[0] for inc in incidents[:5] if inc.frame_ids]
            )
            for inc in incidents[:5]:
                primary_ev = events_by_id.get(inc.source_event_ids[0]) if inc.source_event_ids else None
                ev_status = primary_ev.status.title() if primary_ev else "New"
                is_real_zone = (
                    primary_ev is not None
                    and primary_ev.zone_source == "Real"
                    and inc.zone.strip().lower() not in ("unknown location", "unknown / not configured", "unmapped area")
                )
                zone_display = inc.zone if is_real_zone else "Unknown / Not Confirmed"
                scene_rec = desc_map.get(inc.frame_ids[0]) if inc.frame_ids else None
                scene_cat = (
                    scene_rec.scene_category
                    if scene_rec is not None and scene_rec.processing_status == "completed"
                    else "Unknown"
                )
                if scene_cat != "Unknown":
                    plain_title = f"{inc.object_class.title()} detected in {scene_cat} environment"
                elif is_real_zone:
                    plain_title = f"{inc.object_class.title()} detected in {inc.zone}"
                else:
                    plain_title = f"{inc.object_class.title()} detected"
                st.markdown(
                    f"""
                    <div class="sg-card">
                        <div style="margin-bottom:0.3rem;">
                            {severity_badge_html(inc.severity)}
                            <span class="sg-card-meta" style="float:right;">{html.escape(_format_ts(inc.first_seen))}</span>
                        </div>
                        <div class="sg-card-title">{html.escape(plain_title)}</div>
                        <div class="sg-card-meta">
                            Scene: {html.escape(scene_cat)} &bull;
                            Zone: {html.escape(zone_display)} &bull;
                            Status: {html.escape(ev_status)} &bull;
                            Occurrences: {inc.occurrence_count}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            if st.button("View All", key="dash_view_all_activity"):
                _go("Security Activity")


def render_settings_view(config: AppConfig) -> None:
    """Render operator-friendly Settings view with collapsed Advanced Details."""
    render_page_header(
        "Settings",
        "Application defaults for detection, tracking, schedule, AI, and storage.",
    )

    repo = SQLiteRepository(config.sqlite_db_path)
    repo.initialize()
    total_frames, total_dets = repo.count_frames_and_detections()
    db_size_mb = (
        config.sqlite_db_path.stat().st_size / (1024 * 1024)
        if config.sqlite_db_path.is_file()
        else 0.0
    )

    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            st.subheader("Detection & Tracking")
            st.markdown(f"**Detection Model:** {config.vision_model_name}")
            st.markdown(
                f"**Object Tracking:** {'Enabled' if config.enable_object_tracking else 'Disabled'} "
                f"({config.tracker_config})"
            )
            st.markdown(f"**Frame Sampling Interval:** {config.default_frame_interval_sec:.1f} seconds")
            st.markdown(f"**Minimum Confidence:** {config.detection_confidence_threshold:.0%}")

        with st.container(border=True):
            st.subheader("Operating Schedule")
            st.markdown(
                f"**Operating Hours:** {config.operating_hours_start} – {config.operating_hours_end}"
            )
            st.markdown(f"**Timezone:** {config.operating_timezone}")

    with c2:
        with st.container(border=True):
            st.subheader("AI & Visual Descriptions")
            st.markdown(f"**AI Security Analyst:** {config.llm_provider.title()} ({config.llm_model})")
            st.markdown(f"**Visual Descriptions (VLM):** {config.vlm_provider.title()} ({config.vlm_model})")
            st.markdown(
                f"**API Key Configured:** {'Yes' if (config.google_api_key or config.openai_api_key) else 'Offline fallback'}"
            )

        with st.container(border=True):
            st.subheader("Database Information")
            st.markdown(f"**Database Size:** {db_size_mb:.2f} MB")
            st.markdown(f"**Stored Frames:** {total_frames}")
            st.markdown(f"**Stored Detections:** {total_dets}")

    with st.expander("Advanced Details", expanded=False):
        st.caption(
            f"Model: `{config.vision_model_name}` · Image size: `{config.detection_imgsz}px` · "
            f"NMS IoU: `{config.detection_nms_iou_threshold:.2f}` · "
            f"Max frames/patrol: `{config.max_frames_per_patrol}` · "
            f"Max video size: `{config.max_video_size_mb} MB` · "
            f"SQLite path: `{config.sqlite_db_path}`"
        )
