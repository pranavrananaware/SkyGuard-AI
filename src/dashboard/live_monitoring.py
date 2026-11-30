"""Live Monitoring view for inspecting patrol frames and drone telemetry."""

from pathlib import Path

import streamlit as st

from src.config import AppConfig
from src.dashboard.theme import render_page_header, source_badge_html
from src.database.repository import SQLiteRepository


def render_live_monitoring_view(config: AppConfig) -> None:
    """Render the Live Monitoring frame & telemetry inspection console."""
    render_page_header(
        "Live Monitoring",
        "Inspect patrol frames, AI-annotated views, and drone telemetry per monitoring session.",
    )

    repo = SQLiteRepository(config.sqlite_db_path)
    repo.initialize()
    sessions = repo.list_sessions()

    if not sessions:
        st.info(
            "No monitoring sessions are available yet. Upload a patrol video in "
            "**Video Library** or load sample records in **Detections** to begin."
        )
        return

    session_map = {f"{s.name} ({s.session_id})": s for s in sessions}
    selected_label = st.selectbox("Monitoring Session", options=list(session_map.keys()))
    session = session_map[selected_label]

    tel_source = "Simulated" if session.is_simulated else "Real"
    st.markdown(
        f"{source_badge_html(tel_source)} "
        f"<span style='color:#94A3B8; font-size:0.85rem;'>"
        f"Drone: <strong>{session.drone_id}</strong> &bull; Source: {session.source_type}"
        f"</span>",
        unsafe_allow_html=True,
    )

    frames = repo.get_frames_by_session(session.session_id, limit=500)
    if not frames:
        st.info("This session has no extracted frames yet.")
        return

    if len(frames) > 1:
        frame_idx = st.slider(
            "Timeline Frame",
            min_value=1,
            max_value=len(frames),
            value=1,
            step=1,
        )
        frame = frames[frame_idx - 1]
    else:
        frame = frames[0]

    tel = repo.get_telemetry_by_frame(frame.frame_id)
    all_dets = repo.get_detections_by_frame(frame.frame_id)
    dets = [
        d
        for d in all_dets
        if not d.attributes.get("uncertain", False)
        and d.confidence >= config.detection_confidence_threshold
    ]

    # Telemetry bar
    t1, t2, t3, t4, t5 = st.columns(5)
    t1.metric(
        "Assigned Zone",
        frame.zone,
        "Simulated" if session.is_simulated else "Real GPS",
    )
    t2.metric("Coordinates", f"{frame.latitude:.4f}, {frame.longitude:.4f}")
    t3.metric("Altitude", f"{frame.altitude:.1f} m")
    t4.metric(
        "Speed / Heading",
        f"{tel.speed_mps:.1f} m/s" if tel else "N/A",
        f"{tel.heading_deg:.0f}°" if tel else "",
    )
    t5.metric("Battery", f"{tel.battery_pct:.0f}%" if tel else "N/A", frame.processing_status)

    st.divider()

    # Frame viewers
    img_left, img_right = st.columns(2)
    with img_left:
        st.subheader("Original Frame")
        if frame.image_path and Path(frame.image_path).is_file():
            st.image(frame.image_path, width="stretch")
        else:
            st.info("No image file stored for this frame (metadata-only record).")

    with img_right:
        st.subheader("AI Annotated Frame")
        if frame.annotated_image_path and Path(frame.annotated_image_path).is_file():
            st.image(frame.annotated_image_path, width="stretch")
        else:
            st.info(
                "No annotated image available yet. Run AI detection in **Video Library** "
                "to generate bounding-box overlays."
            )

    st.subheader(f"Detections on Frame #{frame.frame_number}")
    if dets:
        st.dataframe(
            [
                {
                    "Object": d.object_label,
                    "Confidence": f"{d.confidence * 100:.1f}%",
                    "Bounding Box": str(d.bbox) if d.bbox else "N/A",
                    "Model": d.model_name or ("simulated_demo" if "simulated" in d.attributes else "N/A"),
                }
                for d in dets
            ],
            width="stretch",
            hide_index=True,
        )
    else:
        st.caption("No objects detected on this frame.")
