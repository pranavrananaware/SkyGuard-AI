"""Security Activity view for consolidated incident review and evidence inspection."""

from collections import Counter
from pathlib import Path

import streamlit as st

from src.config import AppConfig
from src.context.zone_repository import FacilityZoneRepository
from src.dashboard.theme import render_page_header, severity_badge_html
from src.database.repository import SQLiteRepository
from src.events.models import (
    EventFilterQuery,
    SecurityRuleConfig,
    VALID_EVENT_STATUSES,
)
from src.events.repository import SecurityEventRepository
from src.events.rules import (
    EVENT_TYPE_AFTER_HOURS,
    EVENT_TYPE_PERSON_RESTRICTED,
    EVENT_TYPE_POSSIBLE_LOITERING,
    EVENT_TYPE_VEHICLE_RESTRICTED,
    consolidate_security_incidents,
)
from src.events.service import EventGenerationService

EVENT_TYPES = (
    EVENT_TYPE_PERSON_RESTRICTED,
    EVENT_TYPE_VEHICLE_RESTRICTED,
    EVENT_TYPE_AFTER_HOURS,
    EVENT_TYPE_POSSIBLE_LOITERING,
)


def _format_timestamp_short(ts: str) -> str:
    if not ts:
        return "Unknown time"
    return ts.replace("T", " ").replace("Z", " UTC")[:19]


def render_security_events_view(config: AppConfig) -> None:
    """Render the simplified Security Activity view."""
    render_page_header(
        "Security Activity",
        "Review detected incidents and investigate suspicious activity.",
    )

    db_repo = SQLiteRepository(config.sqlite_db_path)
    db_repo.initialize()
    zone_repo = FacilityZoneRepository(db_repo)
    zone_repo.seed_default_zones()
    event_repo = SecurityEventRepository(db_repo)

    sessions = db_repo.list_sessions()
    all_events, _ = event_repo.list_events(EventFilterQuery(limit=200, offset=0))
    all_incidents = consolidate_security_incidents(all_events)

    if not all_incidents:
        st.info("No security incidents detected in the analyzed footage.")
        if sessions:
            _render_rule_evaluation_expander(config, db_repo, zone_repo, event_repo, sessions)
        return

    # 4 Severity Metrics using consolidated incident counts
    inc_sev_counts = Counter(inc.severity.upper() for inc in all_incidents)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Critical", inc_sev_counts.get("CRITICAL", 0))
    m2.metric("High", inc_sev_counts.get("HIGH", 0))
    m3.metric("Medium", inc_sev_counts.get("MEDIUM", 0))
    m4.metric("Low", inc_sev_counts.get("LOW", 0))

    st.divider()

    # Simple Filters + Collapsible Advanced Filters
    f_col1, f_col2 = st.columns([2, 1])
    with f_col1:
        sev_label = st.radio(
            "Severity",
            options=["All", "Critical", "High", "Medium", "Low"],
            horizontal=True,
            key="activity_sev_filter",
        )
    with f_col2:
        status_filter = st.selectbox(
            "Status",
            options=["All", *VALID_EVENT_STATUSES],
            key="activity_status_filter",
        )

    zones = event_repo.get_distinct_zones()
    with st.expander("Advanced Filters", expanded=False):
        f1, f2, f3 = st.columns(3)
        with f1:
            zone_filter = st.selectbox("Zone", options=["All", *zones])
        with f2:
            date_filter = st.text_input("Date (YYYY-MM-DD)", placeholder="e.g. 2026-11-30")
        with f3:
            type_filter = st.selectbox("Event Type", options=["All", *EVENT_TYPES])

    sev_param = None if sev_label == "All" else sev_label.upper()
    query = EventFilterQuery(
        date=date_filter or None,
        event_type=None if type_filter == "All" else type_filter,
        severity=sev_param,  # type: ignore[arg-type]
        zone=None if zone_filter == "All" else zone_filter,
        status=None if status_filter == "All" else status_filter,  # type: ignore[arg-type]
        limit=200,
        offset=0,
    )
    events, _ = event_repo.list_events(query)
    incidents = consolidate_security_incidents(events)

    if not incidents:
        st.info("No security incidents match the selected filters.")
        _render_rule_evaluation_expander(config, db_repo, zone_repo, event_repo, sessions)
        return

    st.subheader(f"Incidents ({len(incidents)})")
    events_by_id = {ev.event_id: ev for ev in events}
    all_inc_fids = list({fid for inc in incidents for fid in inc.frame_ids[:1]})
    desc_map = db_repo.get_descriptions_for_frames(all_inc_fids)

    for idx, inc in enumerate(incidents):
        primary_ev = events_by_id.get(inc.source_event_ids[0]) if inc.source_event_ids else None
        ev_status = primary_ev.status if primary_ev else "NEW"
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
        scene_desc = (
            scene_rec.description
            if scene_rec is not None and scene_rec.processing_status == "completed"
            else ""
        )

        short_time = _format_timestamp_short(inc.first_seen)
        evidence_path = primary_ev.evidence_image_path if primary_ev else None
        track_suffix = f" (#{inc.track_id})" if inc.track_id is not None else ""
        if scene_cat != "Unknown":
            plain_title = f"{inc.object_class.title()}{track_suffix} detected in {scene_cat} environment"
        elif is_real_zone:
            plain_title = f"{inc.object_class.title()}{track_suffix} detected in {inc.zone}"
        else:
            plain_title = f"{inc.object_class.title()}{track_suffix} detected"
        rules_txt = ", ".join(r.replace("_", " ").title() for r in inc.rule_categories)

        with st.container(border=True):
            top_left, top_right = st.columns([4, 1])
            with top_left:
                st.markdown(
                    f"{severity_badge_html(inc.severity)} &nbsp; **{plain_title}**",
                    unsafe_allow_html=True,
                )
                st.caption(
                    f"Scene: {scene_cat}  •  Configured zone: {zone_display}  •  "
                    f"Time: {short_time}  •  Occurrences: {inc.occurrence_count}  •  Status: {ev_status.title()}"
                )
                if scene_desc:
                    st.write(scene_desc)
                elif rules_txt:
                    st.write(f"Triggered condition: {rules_txt}")
            with top_right:
                if evidence_path and Path(evidence_path).is_file():
                    st.image(evidence_path, width="stretch")

            with st.expander("View Evidence", expanded=False):
                ev_col1, ev_col2 = st.columns([1.4, 1])
                with ev_col1:
                    if evidence_path and Path(evidence_path).is_file():
                        st.image(
                            evidence_path,
                            caption=f"{inc.zone} — {short_time}",
                            width="stretch",
                        )
                    else:
                        st.info("No annotated frame image saved for this incident.")
                with ev_col2:
                    st.markdown(f"**Summary:** {plain_title}")
                    st.markdown(f"**Why Triggered:** {rules_txt or 'Security Rule'}")
                    st.markdown(f"**Object Involved:** {inc.object_class.title()}{track_suffix}")
                    st.markdown(f"**AI Scene:** {scene_cat}")
                    if scene_desc:
                        st.markdown(f"**Scene Description:** {scene_desc}")
                    st.markdown(f"**Configured Zone:** {zone_display}")
                    st.markdown(f"**First Detected:** {_format_timestamp_short(inc.first_seen)}")
                    st.markdown(f"**Last Detected:** {_format_timestamp_short(inc.last_seen)}")
                    st.markdown(f"**Occurrences:** {inc.occurrence_count}")
                    st.markdown(
                        f"**Confidence:** {inc.confidence_min * 100:.0f}% – {inc.confidence_max * 100:.0f}%"
                    )
                    st.markdown(f"**Frames:** {len(inc.frame_ids)} frame(s)")
                    if inc.track_id is not None:
                        st.caption(
                            f"Track #{inc.track_id} ({inc.matching_method}) — inspect full Track History in Video Report."
                        )

                    b1, b2, b3 = st.columns(3)
                    if b1.button("Mark Reviewed", key=f"inc_rev_{idx}_{inc.incident_key}", width="stretch"):
                        for eid in inc.source_event_ids:
                            event_repo.update_event_status(eid, "REVIEWING")
                        st.rerun()
                    if b2.button("Confirm Incident", key=f"inc_conf_{idx}_{inc.incident_key}", width="stretch"):
                        for eid in inc.source_event_ids:
                            event_repo.update_event_status(eid, "CONFIRMED")
                        st.rerun()
                    if b3.button("Dismiss", key=f"inc_dis_{idx}_{inc.incident_key}", width="stretch"):
                        for eid in inc.source_event_ids:
                            event_repo.update_event_status(eid, "DISMISSED")
                        st.rerun()

                with st.expander("Advanced Details", expanded=False):
                    st.markdown(f"**Incident Key:** `{inc.incident_key}`")
                    st.markdown(f"**Underlying Event IDs ({len(inc.source_event_ids)}):** `{', '.join(inc.source_event_ids)}`")
                    st.markdown(f"**Rules:** `{', '.join(inc.rule_categories)}` | **Window:** `{inc.first_seen}` → `{inc.last_seen}`")
                    if primary_ev:
                        st.markdown(
                            f"**Session:** `{inc.session_id}` | "
                            f"**Zone Source:** `{primary_ev.zone_source}` | "
                            f"**Frame IDs:** `{', '.join(inc.frame_ids)}`"
                        )

    _render_rule_evaluation_expander(config, db_repo, zone_repo, event_repo, sessions)


def _render_rule_evaluation_expander(
    config: AppConfig,
    db_repo: SQLiteRepository,
    zone_repo: FacilityZoneRepository,
    event_repo: SecurityEventRepository,
    sessions: list,
) -> None:
    """Render collapsed Rule Evaluation & Configuration controls."""
    configured_restricted = zone_repo.get_restricted_zone_names(("High", "Critical"))
    default_restricted_str = (
        ", ".join(configured_restricted)
        if configured_restricted
        else ", ".join(config.restricted_zones)
    )
    with st.expander("Advanced Details: Re-evaluate Security Rules", expanded=False):
        r1, r2, r3 = st.columns(3)
        with r1:
            restricted_str = st.text_input(
                "Restricted Zones",
                value=default_restricted_str,
            )
            person_conf = st.slider("Person Min Confidence", 0.10, 0.95, 0.50, 0.05)
        with r2:
            op_start = st.text_input("Operating Hours Start (HH:MM)", value=config.operating_hours_start)
            op_end = st.text_input("Operating Hours End (HH:MM)", value=config.operating_hours_end)
            op_tz = st.text_input("Operating Timezone", value=config.operating_timezone)
        with r3:
            loiter_obs = int(st.number_input("Loitering Min Observations", 2, 20, 3, 1))
            loiter_dur = float(st.number_input("Loitering Min Duration (sec)", 5, 600, 20, 5))
            vehicle_conf = st.slider("Vehicle Min Confidence", 0.10, 0.95, 0.50, 0.05)

        target_session = st.selectbox(
            "Target Session",
            options=["All Sessions", *[s.session_id for s in sessions]],
            index=0,
        )

        if st.button("Evaluate Security Rules", type="primary"):
            try:
                rule_cfg = SecurityRuleConfig(
                    restricted_zones=tuple(
                        z.strip() for z in restricted_str.split(",") if z.strip()
                    ),
                    person_confidence_threshold=person_conf,
                    vehicle_confidence_threshold=vehicle_conf,
                    operating_hours_start=op_start,
                    operating_hours_end=op_end,
                    operating_timezone=op_tz,
                    loitering_min_observations=loiter_obs,
                    loitering_min_duration_sec=loiter_dur,
                )
            except ValueError as exc:
                st.error(f"Invalid rule configuration: {exc}")
            else:
                gen_service = EventGenerationService(
                    db_repository=db_repo,
                    rule_config=rule_cfg,
                    event_repository=event_repo,
                )
                if target_session == "All Sessions":
                    summary = gen_service.evaluate_all_sessions()
                else:
                    summary = gen_service.evaluate_session(target_session)
                st.success(
                    f"Evaluated {summary.sessions_evaluated} session(s): "
                    f"**{summary.events_inserted}** new event(s) saved."
                )
                st.rerun()
