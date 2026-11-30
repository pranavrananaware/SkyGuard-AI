"""AI Security Analyst page connected to GroundedSecurityAnalystAgent."""

from pathlib import Path

import streamlit as st

from src.agent.analyst import AnalystResponse, GroundedSecurityAnalystAgent
from src.config import AppConfig
from src.dashboard.theme import render_page_header, severity_badge_html
from src.database.repository import SQLiteRepository

SUGGESTED_QUESTIONS: tuple[str, ...] = (
    "Summarize the latest video.",
    "What vehicles were detected?",
    "Were any people detected?",
    "Show critical security incidents.",
    "What happened in the Restricted Area?",
    "Were there any after-hours detections?",
    "Summarize recent activity.",
)


def _render_response_card(resp: AnalystResponse, msg_idx: int) -> None:
    st.markdown(resp.answer)

    if resp.fallback_reason:
        st.caption(f"Note: {resp.fallback_reason}")

    if resp.referenced_frame_ids or resp.referenced_event_ids:
        with st.expander(
            f"Evidence Details ({len(resp.evidence_frames)} frame(s), "
            f"{len(resp.evidence_events)} event(s))",
            expanded=False,
        ):
            if resp.evidence_events:
                st.markdown("**Cited Incidents:**")
                for ev in resp.evidence_events[:8]:
                    st.markdown(
                        f"{severity_badge_html(ev.severity)} **{ev.title}** · "
                        f"{ev.start_timestamp[:19].replace('T', ' ')} · Status: {ev.status.title()}",
                        unsafe_allow_html=True,
                    )

            if resp.evidence_frames:
                st.markdown("**Cited Frames:**")
                for f_idx, frame in enumerate(resp.evidence_frames[:6]):
                    c1, c2 = st.columns([1, 3])
                    with c1:
                        thumb = frame.annotated_image_path or frame.image_path
                        if thumb and Path(thumb).is_file():
                            st.image(thumb, width="stretch")
                    with c2:
                        dets_txt = (
                            ", ".join(
                                (
                                    f"{d.label.title()} #{d.track_id} · {d.confidence * 100:.0f}%"
                                    if d.track_id is not None
                                    else f"{d.label.title()} · {d.confidence * 100:.0f}%"
                                )
                                for d in frame.detections
                            )
                            or "No objects detected"
                        )
                        st.markdown(
                            f"**{frame.zone}** · {frame.timestamp[:19].replace('T', ' ')}"
                        )
                        st.caption(dets_txt)
                        if frame.vlm_description:
                            st.write(frame.vlm_description)
                        if frame.session_id and st.button(
                            "Open Video Report",
                            key=f"ai_open_rep_{msg_idx}_{f_idx}_{frame.frame_id}",
                        ):
                            st.session_state["last_ingested_session_id"] = frame.session_id
                            st.session_state["current_page"] = "Analyze Video"
                            st.rerun()


def render_ai_assistant_view(config: AppConfig) -> None:
    """Render the simplified AI Security Analyst chat interface."""
    render_page_header(
        "AI Security Analyst",
        "Ask questions about analyzed drone footage and detected security activity.",
    )

    db_repo = SQLiteRepository(config.sqlite_db_path)
    db_repo.initialize()
    sessions = db_repo.list_sessions()

    if not sessions:
        st.info("Upload your first drone video to start asking questions.")
        if st.button("Analyze Video", type="primary"):
            st.session_state["current_page"] = "Analyze Video"
            st.rerun()
        return

    agent = GroundedSecurityAnalystAgent(db_repository=db_repo, config=config)

    if "assistant_history" not in st.session_state:
        st.session_state["assistant_history"] = []

    st.caption("SUGGESTED QUESTIONS")
    for row_start in range(0, len(SUGGESTED_QUESTIONS), 3):
        row_qs = SUGGESTED_QUESTIONS[row_start : row_start + 3]
        cols = st.columns(len(row_qs))
        chosen_here: str | None = None
        for col, q_text in zip(cols, row_qs):
            if col.button(q_text, key=f"sug_{q_text}", width="stretch"):
                chosen_here = q_text
        if chosen_here:
            st.session_state["pending_assistant_q"] = chosen_here

    if not st.session_state["assistant_history"]:
        st.info("Ask a question about your analyzed videos.")

    for idx, entry in enumerate(st.session_state["assistant_history"]):
        with st.chat_message("user"):
            st.write(entry["question"])
        with st.chat_message("assistant"):
            _render_response_card(entry["response"], idx)

    user_prompt = st.chat_input("Ask a question about your analyzed videos...")
    active_question = st.session_state.pop("pending_assistant_q", None) or user_prompt

    if active_question:
        with st.spinner("Analyzing footage records..."):
            resp = agent.ask(active_question)
        st.session_state["assistant_history"].append(
            {"question": active_question, "response": resp}
        )
        st.rerun()
