"""Search Security Records page backed by SQLiteFrameSearchService."""

from pathlib import Path

import streamlit as st

from src.config import AppConfig
from src.dashboard.theme import render_page_header
from src.database.repository import SQLiteRepository
from src.indexing.search import FrameSearchQuery, SQLiteFrameSearchService
from src.vision.vlm import SCENE_CATEGORIES

QUICK_CLASS_FILTERS: tuple[tuple[str, str], ...] = (
    ("Person", "person"),
    ("Car", "car"),
    ("Truck", "truck"),
    ("Bus", "bus"),
    ("Motorcycle", "motorcycle"),
    ("Bicycle", "bicycle"),
)


def _format_timestamp_short(ts: str) -> str:
    if not ts:
        return "Unknown time"
    return ts.replace("T", " ").replace("Z", " UTC")[:19]


def render_frame_explorer_view(config: AppConfig) -> None:
    """Render the simplified Search Security Records page."""
    render_page_header(
        "Search Security Records",
        "Search people, vehicles, objects, frames, and security events.",
    )

    repo = SQLiteRepository(config.sqlite_db_path)
    repo.initialize()
    search_service = SQLiteFrameSearchService(repo)

    total_frames, _ = repo.count_frames_and_detections()
    if total_frames == 0:
        st.info("Upload your first drone video to start monitoring activity.")
        if st.button("Analyze Video", type="primary"):
            st.session_state["current_page"] = "Analyze Video"
            st.rerun()
        return

    # Prominent Search Input
    kw_input = st.text_input(
        "Search",
        placeholder="Search for a person, truck, car, event, or zone...",
        key="search_kw",
        label_visibility="collapsed",
    )

    # Quick-filter buttons
    q_cols = st.columns(len(QUICK_CLASS_FILTERS) + 1)
    for col, (label, cls_val) in zip(q_cols[:-1], QUICK_CLASS_FILTERS):
        if col.button(label, key=f"quick_cls_{cls_val}", width="stretch"):
            st.session_state["search_obj"] = cls_val
            st.rerun()
    def _clear_search_filters() -> None:
        st.session_state["search_obj"] = ""
        st.session_state["search_kw"] = ""
        st.session_state["search_zone"] = "All"

    q_cols[-1].button(
        "Clear",
        key="quick_cls_clear",
        width="stretch",
        on_click=_clear_search_filters,
    )

    zones = repo.get_distinct_zones()
    sessions = repo.list_sessions()
    session_name_map = {
        s.session_id: (s.name or s.session_id)
        for s in sessions
    }

    with st.expander("Filters", expanded=False):
        a1, a2, a3 = st.columns(3)
        with a1:
            obj_input = st.text_input(
                "Object Type",
                key="search_obj",
                placeholder="e.g. person, car, truck",
            )
            min_conf = st.slider(
                "Minimum Confidence",
                0.0,
                1.0,
                float(config.detection_confidence_threshold),
                0.05,
            )
        with a2:
            zone_options = ["All", *zones]
            cur_zone = st.session_state.get("search_zone", "All")
            if cur_zone not in zone_options:
                cur_zone = "All"
            selected_zone = st.selectbox(
                "Zone",
                options=zone_options,
                index=zone_options.index(cur_zone),
            )
            selected_session = st.selectbox(
                "Video",
                options=["All", *[s.session_id for s in sessions]],
                format_func=lambda sid: "All Videos" if sid == "All" else session_name_map.get(sid, sid),
            )
        with a3:
            selected_scene = st.selectbox(
                "AI Scene Category",
                options=["All", *SCENE_CATEGORIES],
            )
            start_ts = st.text_input("Start Date / Time (ISO-8601)", placeholder="2026-11-30T00:00:00Z")
            end_ts = st.text_input("End Date / Time (ISO-8601)", placeholder="2026-11-30T23:59:59Z")
            sec_classes_only = st.checkbox("Security classes only", value=True)

    active_obj = st.session_state.get("search_obj", "") or obj_input

    try:
        query = FrameSearchQuery(
            object_label=active_obj or None,
            min_confidence=min_conf if min_conf > 0.0 else None,
            zone=None if selected_zone == "All" else selected_zone,
            session_id=None if selected_session == "All" else selected_session,
            start_timestamp=start_ts or None,
            end_timestamp=end_ts or None,
            keyword=kw_input or None,
            scene_category=None if selected_scene == "All" else selected_scene,
            security_classes_only=sec_classes_only,
            limit=30,
            offset=0,
        )
    except ValueError as exc:
        st.error(f"Invalid search filter: {exc}")
        return

    response = search_service.search_frames(query)

    st.divider()
    matching_frames = response.total_count
    matching_detections = sum(len(it.detections) for it in response.results)
    matching_unique_tracks = len(
        {
            (it.frame.session_id, d.track_id)
            for it in response.results
            for d in it.detections
            if d.track_id is not None
        }
    )
    if not response.results:
        st.info("No matching records found. Try changing your search or filters.")
        return

    sc1, sc2, sc3 = st.columns(3)
    sc1.metric(
        "Unique Objects (This Page)",
        matching_unique_tracks,
        help="Unique tracked objects visible on the current results page.",
    )
    sc2.metric(
        "Matching Frames (Total)",
        matching_frames,
        help="Total frames matching your current search and filters.",
    )
    sc3.metric(
        "Detections (This Page)",
        matching_detections,
        help="Detections shown on the current results page.",
    )

    desc_map = repo.get_descriptions_for_frames([it.frame.frame_id for it in response.results])
    for idx, item in enumerate(response.results):
        frame = item.frame
        video_name = session_name_map.get(frame.session_id, frame.session_id)
        short_time = _format_timestamp_short(frame.timestamp)
        srec = desc_map.get(frame.frame_id)
        scene_txt = (
            f"Scene: {srec.scene_category}"
            if srec is not None and srec.processing_status == "completed" and srec.scene_category != "Unknown"
            else "Scene: Unknown"
        )
        dets_summary = (
            ", ".join(
                (
                    f"{d.object_label.title()} #{d.track_id} · {d.confidence * 100:.0f}%"
                    if d.track_id is not None
                    else f"{d.object_label.title()} · {d.confidence * 100:.0f}%"
                )
                for d in item.detections
            )
            or "No objects detected"
        )

        with st.container(border=True):
            c_img, c_meta = st.columns([1.2, 2])
            with c_img:
                img_path = (
                    frame.annotated_image_path
                    if frame.annotated_image_path and Path(frame.annotated_image_path).is_file()
                    else frame.image_path
                )
                if img_path and Path(img_path).is_file():
                    st.image(img_path, width="stretch")
                else:
                    st.caption("No frame preview available.")
            with c_meta:
                st.markdown(f"**{video_name}**")
                st.caption(f"{scene_txt}  •  Zone: {frame.zone}  •  Time: {short_time}  •  Frame #{frame.frame_number}")
                st.markdown(f"**Objects:** {dets_summary}")
                if st.button(
                    "Open Video Report",
                    key=f"open_report_{idx}_{frame.frame_id}",
                ):
                    st.session_state["last_ingested_session_id"] = frame.session_id
                    st.session_state["current_page"] = "Analyze Video"
                    st.rerun()
