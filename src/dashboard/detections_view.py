"""Searchable Detections page with thumbnails, sorting, and evidence inspection."""

from pathlib import Path

import streamlit as st

from src.config import AppConfig
from src.dashboard.theme import render_page_header, source_badge_html
from src.database.repository import SQLiteRepository
from src.indexing.search import FrameSearchQuery, SQLiteFrameSearchService
from src.vision.detector import SECURITY_RELEVANT_CLASSES


def render_detections_view(config: AppConfig) -> None:
    """Render the searchable Detections view."""
    render_page_header(
        "Detections",
        "Inspect AI object detections, confidence scores, timestamps, and frame evidence.",
    )

    repo = SQLiteRepository(config.sqlite_db_path)
    repo.initialize()
    search_service = SQLiteFrameSearchService(repo)

    sessions = repo.list_sessions()
    zones = repo.get_distinct_zones()
    labels = repo.get_distinct_object_labels()

    f1, f2, f3, f4, f5 = st.columns(5)
    with f1:
        selected_label = st.selectbox("Object Class", options=["All", *labels])
    with f2:
        selected_zone = st.selectbox("Assigned Zone", options=["All", *zones])
    with f3:
        selected_session = st.selectbox(
            "Video / Session", options=["All", *[s.session_id for s in sessions]]
        )
    with f4:
        min_conf = st.slider(
            "Min Confidence",
            0.0,
            1.0,
            float(config.detection_confidence_threshold),
            0.05,
        )
    with f5:
        sort_by = st.selectbox(
            "Sort By",
            options=["Newest First", "Highest Confidence", "Object Class"],
        )

    response = search_service.search_frames(
        FrameSearchQuery(
            object_label=None if selected_label == "All" else selected_label,
            zone=None if selected_zone == "All" else selected_zone,
            session_id=None if selected_session == "All" else selected_session,
            min_confidence=min_conf if min_conf > 0.0 else None,
            security_classes_only=True,
            limit=100,
            offset=0,
        )
    )

    # Flatten detections paired with their frame
    records = []
    for item in response.results:
        for det in item.detections:
            if selected_label != "All" and det.object_label.lower() != selected_label.lower():
                continue
            if min_conf > 0.0 and det.confidence < min_conf:
                continue
            records.append((item.frame, det))

    if sort_by == "Highest Confidence":
        records.sort(key=lambda pair: pair[1].confidence, reverse=True)
    elif sort_by == "Object Class":
        records.sort(key=lambda pair: pair[1].object_label.lower())
    else:
        records.sort(key=lambda pair: pair[0].timestamp, reverse=True)

    show_uncertain_separately = st.checkbox(
        "Display uncertain detections separately",
        value=True,
        help="Separates low-confidence detections tagged as uncertain from primary detections.",
    )

    if show_uncertain_separately:
        primary_records = [r for r in records if not r[1].attributes.get("uncertain", False)]
        uncertain_records = [r for r in records if r[1].attributes.get("uncertain", False)]
    else:
        primary_records = records
        uncertain_records = []

    if not primary_records and not uncertain_records:
        st.info(
            "No detections found for the selected filters. Analyze a video in "
            "**Video Analysis** or load sample records in **Search**."
        )
        return

    st.caption(f"Showing {len(primary_records)} primary detection record(s)")

    if primary_records:
        st.dataframe(
            [
                {
                    "Object": det.object_label,
                    "Track ID": f"#{det.track_id}" if det.track_id is not None else "—",
                    "Confidence": f"{det.confidence * 100:.1f}%",
                    "Timestamp": frame.timestamp,
                    "Video / Session": frame.session_id,
                    "Frame #": frame.frame_number,
                    "Assigned Zone": frame.zone,
                    "Model": det.model_name or ("simulated_demo" if "simulated" in det.attributes else "N/A"),
                }
                for frame, det in primary_records
            ],
            width="stretch",
            hide_index=True,
        )

    if uncertain_records:
        with st.expander(f"Uncertain Detections ({len(uncertain_records)}) — Excluded from Security Alerts", expanded=False):
            st.caption(
                "These detections fell below the primary confidence threshold and are preserved "
                "with their original labels (never relabeled as vehicles)."
            )
            st.dataframe(
                [
                    {
                        "Original Label": det.object_label,
                        "Confidence": f"{det.confidence * 100:.1f}%",
                        "Timestamp": frame.timestamp,
                        "Frame #": frame.frame_number,
                        "Assigned Zone": frame.zone,
                    }
                    for frame, det in uncertain_records
                ],
                width="stretch",
                hide_index=True,
            )

    st.subheader("Detection Evidence & Frame Details")
    for frame, det in primary_records[:20]:
        with st.expander(
            f"{det.object_label} ({det.confidence * 100:.0f}%) · "
            f"Frame #{frame.frame_number} · {frame.zone} · {frame.timestamp}"
        ):
            c1, c2 = st.columns([1.2, 1.8])
            with c1:
                thumb = frame.annotated_image_path or frame.image_path
                if thumb and Path(thumb).is_file():
                    st.image(thumb, caption=f"Frame #{frame.frame_number}", width="stretch")
                else:
                    st.info("No image stored for this record.")
            with c2:
                st.markdown(
                    f"{source_badge_html('Simulated')} **Assigned Zone:** `{frame.zone}`",
                    unsafe_allow_html=True,
                )
                st.markdown(f"**Object Class:** `{det.object_label}` (`{det.confidence * 100:.1f}%`)")
                st.markdown(f"**Bounding Box:** `{det.bbox if det.bbox else 'N/A'}`")
                st.markdown(f"**Session:** `{frame.session_id}` · **Frame:** `#{frame.frame_number}`")
                st.markdown(f"**Timestamp:** `{frame.timestamp}`")
                vlm_rec = repo.get_frame_description(frame.frame_id)
                if vlm_rec is not None and vlm_rec.processing_status == "completed":
                    st.markdown(f"**VLM Description ({vlm_rec.model_name}):** {vlm_rec.description}")
                    if vlm_rec.yolo_vlm_disagreement and vlm_rec.disagreement_note:
                        st.warning(f"YOLO/VLM Disagreement: {vlm_rec.disagreement_note}")
                if frame.scene_description:
                    st.caption(frame.scene_description)
