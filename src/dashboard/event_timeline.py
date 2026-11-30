"""Chronological Event Timeline view for security incidents."""

import html
from pathlib import Path

import streamlit as st

from src.config import AppConfig
from src.dashboard.theme import render_page_header, severity_badge_html, source_badge_html
from src.database.repository import SQLiteRepository
from src.events.models import EventFilterQuery, VALID_EVENT_SEVERITIES
from src.events.repository import SecurityEventRepository
from src.events.rules import (
    EVENT_TYPE_AFTER_HOURS,
    EVENT_TYPE_PERSON_RESTRICTED,
    EVENT_TYPE_POSSIBLE_LOITERING,
    EVENT_TYPE_VEHICLE_RESTRICTED,
)

EVENT_TYPES = (
    EVENT_TYPE_PERSON_RESTRICTED,
    EVENT_TYPE_VEHICLE_RESTRICTED,
    EVENT_TYPE_AFTER_HOURS,
    EVENT_TYPE_POSSIBLE_LOITERING,
)


def render_event_timeline_view(config: AppConfig) -> None:
    """Render a chronological security incident timeline."""
    render_page_header(
        "Event Timeline",
        "Chronological feed of detected security events, supporting evidence, and rule explanations.",
    )

    db_repo = SQLiteRepository(config.sqlite_db_path)
    db_repo.initialize()
    event_repo = SecurityEventRepository(db_repo)

    zones = event_repo.get_distinct_zones()
    all_labels = db_repo.get_distinct_object_labels()

    f1, f2, f3, f4, f5 = st.columns(5)
    with f1:
        date_filter = st.text_input("Date (YYYY-MM-DD)", placeholder="e.g. 2026-11-29")
    with f2:
        object_filter = st.selectbox("Detected Object", options=["All", *all_labels])
    with f3:
        zone_filter = st.selectbox("Zone", options=["All", *zones])
    with f4:
        sev_filter = st.selectbox("Severity", options=["All", *VALID_EVENT_SEVERITIES])
    with f5:
        type_filter = st.selectbox("Event Type", options=["All", *EVENT_TYPES])

    query = EventFilterQuery(
        date=date_filter or None,
        zone=None if zone_filter == "All" else zone_filter,
        severity=None if sev_filter == "All" else sev_filter,  # type: ignore[arg-type]
        event_type=None if type_filter == "All" else type_filter,
        limit=50,
        offset=0,
    )
    events, _ = event_repo.list_events(query)

    if object_filter != "All":
        target = object_filter.lower()
        events = [
            ev for ev in events if any(lbl.lower() == target for lbl in ev.object_labels)
        ]

    if not events:
        st.info(
            "No security events match your filters. Analyze a video in **Video Analysis** "
            "or evaluate rules in **Security Alerts**."
        )
        return

    st.caption(f"Showing {len(events)} chronological event(s)")

    for ev in events:
        c_thumb, c_body = st.columns([1, 3.5])
        with c_thumb:
            if ev.evidence_image_path and Path(ev.evidence_image_path).is_file():
                st.image(ev.evidence_image_path, width="stretch")
            else:
                st.markdown(
                    '<div class="sg-card" style="text-align:center; padding:1.5rem 0.5rem;">'
                    '<span class="sg-card-meta">No Thumbnail</span></div>',
                    unsafe_allow_html=True,
                )
        with c_body:
            badges = (
                f"{severity_badge_html(ev.severity)}"
                f"{source_badge_html(ev.zone_source)}"
            )
            objects_str = ", ".join(
                f"{lbl} ({conf * 100:.0f}%)"
                for lbl, conf in zip(ev.object_labels, ev.confidence_scores)
            ) or ", ".join(ev.object_labels)
            st.markdown(
                f"""
                <div class="sg-card">
                    <div style="margin-bottom:0.35rem;">
                        {badges}
                        <span class="sg-card-meta" style="float:right;">
                            {html.escape(ev.start_timestamp)} &bull; Status: <strong>{html.escape(ev.status)}</strong>
                        </span>
                    </div>
                    <div class="sg-card-title">{html.escape(ev.title)}</div>
                    <div class="sg-card-meta">
                        <strong>Objects:</strong> {html.escape(objects_str or 'N/A')} &bull;
                        <strong>Occurrences:</strong> {ev.occurrence_count} &bull;
                        <strong>Zone:</strong> {html.escape(ev.zone)} &bull;
                        <strong>Time Source:</strong> {html.escape(ev.timestamp_source)}<br/>
                        <strong>Window:</strong> {html.escape(ev.start_timestamp)} &rarr; {html.escape(ev.end_timestamp)}<br/>
                        {html.escape(ev.explanation)}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
