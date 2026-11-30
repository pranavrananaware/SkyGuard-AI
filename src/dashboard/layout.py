"""Streamlit page configuration, clean 7-item sidebar, and state-backed routing."""

import streamlit as st

from src.config import get_config
from src.dashboard.ai_assistant import render_ai_assistant_view
from src.dashboard.facility_zones import render_facility_zones_view
from src.dashboard.frame_explorer import render_frame_explorer_view
from src.dashboard.security_events import render_security_events_view
from src.dashboard.theme import apply_saas_theme
from src.dashboard.video_ingestion import render_video_ingestion_view
from src.dashboard.views import render_overview_view, render_settings_view

PRIMARY_NAV_ITEMS: tuple[tuple[str, str], ...] = (
    ("Dashboard", "▪"),
    ("Analyze Video", "▪"),
    ("Security Activity", "▪"),
    ("Search", "▪"),
    ("Facility Zones", "▪"),
    ("AI Security Analyst", "▪"),
    ("Settings", "▪"),
)

_PAGE_ALIASES: dict[str, str] = {
    "Overview": "Dashboard",
    "Video Analysis": "Analyze Video",
    "Activity & Alerts": "Security Activity",
    "Security Alerts": "Security Activity",
    "Event Timeline": "Security Activity",
    "Detections": "Search",
    "AI Assistant": "AI Security Analyst",
}


def navigate_to(page_name: str) -> None:
    """Update the active dashboard page in session state."""
    st.session_state["current_page"] = _PAGE_ALIASES.get(page_name, page_name)


def render_app() -> None:
    """Render the SkyGuard AI clean SaaS dashboard."""
    config = get_config()

    st.set_page_config(
        page_title=f"{config.app_name} — Security Monitoring",
        page_icon="🛡️",
        layout="wide",
        initial_sidebar_state="auto",
    )
    apply_saas_theme()

    if "current_page" not in st.session_state:
        st.session_state["current_page"] = "Dashboard"

    current_page: str = _PAGE_ALIASES.get(
        st.session_state["current_page"], st.session_state["current_page"]
    )
    st.session_state["current_page"] = current_page

    with st.sidebar:
        st.markdown(
            """
            <div style="padding: 0.25rem 0 1.1rem 0;">
                <div style="font-size: 1.15rem; font-weight: 700; color: #172033; letter-spacing: -0.02em;">
                    SkyGuard AI
                </div>
                <div style="font-size: 0.78rem; color: #64748B;">
                    Drone Security Monitoring
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        for page_name, _ in PRIMARY_NAV_ITEMS:
            is_active = current_page == page_name
            if st.button(
                page_name,
                key=f"nav_{page_name}",
                type="primary" if is_active else "secondary",
                width="stretch",
            ):
                st.session_state["current_page"] = page_name
                st.rerun()

    if current_page == "Dashboard":
        render_overview_view(config)
    elif current_page == "Analyze Video":
        render_video_ingestion_view(config)
    elif current_page == "Security Activity":
        render_security_events_view(config)
    elif current_page == "Search":
        render_frame_explorer_view(config)
    elif current_page == "Facility Zones":
        render_facility_zones_view(config)
    elif current_page == "AI Security Analyst":
        render_ai_assistant_view(config)
    elif current_page == "Settings":
        render_settings_view(config)
    else:
        render_overview_view(config)
