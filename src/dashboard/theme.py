"""Minimal white SaaS styling and UI helper components for SkyGuard AI."""

import html

import streamlit as st


def apply_saas_theme() -> None:
    """Inject clean minimal light-mode SaaS CSS."""
    st.markdown(
        """
        <style>
        /* Clean light SaaS workspace & typography */
        .stApp {
            background-color: #F7F8FA;
            color: #172033;
        }
        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
            max-width: 1240px;
        }
        h1, h2, h3 {
            color: #172033;
            letter-spacing: -0.02em;
            font-weight: 600;
        }
        /* White collapsible sidebar */
        section[data-testid="stSidebar"] {
            background-color: #FFFFFF;
            border-right: 1px solid #E2E8F0;
        }
        section[data-testid="stSidebar"] div[data-testid="stButton"] > button {
            justify-content: flex-start !important;
            text-align: left !important;
            border-radius: 8px;
            border: 1px solid transparent;
            padding: 0.5rem 0.75rem;
            font-weight: 500;
            transition: background-color 0.15s ease, border-color 0.15s ease;
        }
        section[data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="secondary"] {
            background-color: transparent;
            color: #334155;
        }
        section[data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="secondary"]:hover {
            background-color: #F1F5F9;
            color: #0F172A;
        }
        section[data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="primary"] {
            background-color: #EFF6FF !important;
            color: #1D4ED8 !important;
            border: 1px solid #BFDBFE !important;
            font-weight: 600;
        }
        /* Compact metric cards */
        div[data-testid="stMetric"] {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 12px;
            padding: 0.9rem 1.05rem;
            box-shadow: 0 1px 2px rgba(23, 32, 51, 0.03);
        }
        div[data-testid="stMetricLabel"] {
            color: #64748B;
            font-size: 0.82rem;
            font-weight: 500;
        }
        div[data-testid="stMetricValue"] {
            color: #172033;
            font-size: 1.55rem;
            font-weight: 600;
        }
        /* Primary buttons */
        button[kind="primary"] {
            background-color: #2563EB !important;
            border-color: #2563EB !important;
            border-radius: 8px !important;
        }
        button[kind="secondary"] {
            border-radius: 8px !important;
        }
        /* Empty state hero card */
        .sg-empty-hero {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 14px;
            padding: 2.25rem 2rem;
            text-align: center;
            box-shadow: 0 1px 3px rgba(23, 32, 51, 0.04);
            margin: 1rem 0 1.5rem 0;
        }
        .sg-empty-hero h3 {
            color: #172033;
            margin-bottom: 0.4rem;
        }
        .sg-empty-hero p {
            color: #64748B;
            font-size: 0.95rem;
            margin-bottom: 0;
        }
        /* Responsive adjustments */
        @media (max-width: 768px) {
            .block-container {
                padding-left: 1rem;
                padding-right: 1rem;
            }
        }
        /* Expanders */
        div[data-testid="stExpander"] {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
        }
        /* Light SaaS card */
        .sg-card {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 1rem 1.15rem;
            margin-bottom: 0.75rem;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
            transition: border-color 0.15s ease, background-color 0.15s ease;
        }
        .sg-card:hover {
            border-color: #CBD5E1;
            background-color: #F8FAFC;
        }
        .sg-card-title {
            color: #0F172A;
            font-size: 0.96rem;
            font-weight: 600;
            margin-bottom: 0.2rem;
        }
        .sg-card-meta {
            color: #475569;
            font-size: 0.83rem;
            line-height: 1.45;
        }
        /* Clickable Home Navigation Cards */
        .st-key-nav_grid div[data-testid="stButton"] > button {
            background-color: #FFFFFF !important;
            border: 1px solid #E2E8F0 !important;
            border-radius: 10px !important;
            padding: 1.1rem 1.25rem !important;
            text-align: left !important;
            justify-content: flex-start !important;
            align-items: flex-start !important;
            height: auto !important;
            min-height: 112px !important;
            color: #0F172A !important;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
            cursor: pointer;
            transition: border-color 0.15s ease, background-color 0.15s ease;
        }
        .st-key-nav_grid div[data-testid="stButton"] > button p {
            white-space: pre-line !important;
            overflow: visible !important;
            text-overflow: unset !important;
            text-align: left !important;
            line-height: 1.5 !important;
            margin: 0 !important;
        }
        .st-key-nav_grid div[data-testid="stButton"] > button:hover {
            border-color: #2563EB !important;
            background-color: #F8FAFC !important;
            color: #0F172A !important;
        }
        /* Dashboard Quick Actions Cards */
        .st-key-quick_actions_grid div[data-testid="stButton"] > button {
            border-radius: 12px !important;
            padding: 1.05rem 1.2rem !important;
            text-align: left !important;
            justify-content: flex-start !important;
            align-items: flex-start !important;
            height: auto !important;
            min-height: 108px !important;
            box-shadow: 0 1px 2px rgba(23, 32, 51, 0.03);
            cursor: pointer;
            transition: border-color 0.15s ease, background-color 0.15s ease;
        }
        .st-key-quick_actions_grid div[data-testid="stButton"] > button p {
            white-space: pre-line !important;
            overflow: visible !important;
            text-overflow: unset !important;
            text-align: left !important;
            line-height: 1.45 !important;
            margin: 0 !important;
            font-weight: 500;
        }
        .st-key-quick_actions_grid div[data-testid="stButton"] > button[kind="primary"] {
            background-color: #2563EB !important;
            border: 1px solid #2563EB !important;
            color: #FFFFFF !important;
        }
        .st-key-quick_actions_grid div[data-testid="stButton"] > button[kind="primary"]:hover {
            background-color: #1D4ED8 !important;
            border-color: #1D4ED8 !important;
            color: #FFFFFF !important;
        }
        .st-key-quick_actions_grid div[data-testid="stButton"] > button[kind="secondary"] {
            background-color: #FFFFFF !important;
            border: 1px solid #E2E8F0 !important;
            color: #172033 !important;
        }
        .st-key-quick_actions_grid div[data-testid="stButton"] > button[kind="secondary"]:hover {
            border-color: #2563EB !important;
            background-color: #F8FAFC !important;
            color: #172033 !important;
        }
        /* Workflow step pills */
        .sg-step-pill {
            display: inline-block;
            background-color: #EFF6FF;
            color: #1D4ED8;
            border: 1px solid #BFDBFE;
            border-radius: 8px;
            padding: 0.3rem 0.65rem;
            font-size: 0.78rem;
            font-weight: 600;
        }
        /* Severity & source badges */
        .sg-badge {
            display: inline-block;
            padding: 0.15rem 0.55rem;
            border-radius: 999px;
            font-size: 0.72rem;
            font-weight: 600;
            letter-spacing: 0.02em;
            margin-right: 0.35rem;
        }
        .sg-badge-critical { background: #FEE2E2; color: #DC2626; border: 1px solid #FECACA; }
        .sg-badge-high { background: #FFEDD5; color: #EA580C; border: 1px solid #FED7AA; }
        .sg-badge-medium { background: #FEF3C7; color: #CA8A04; border: 1px solid #FDE68A; }
        .sg-badge-low { background: #EFF6FF; color: #2563EB; border: 1px solid #BFDBFE; }
        .sg-badge-sim { background: #F1F5F9; color: #475569; border: 1px solid #CBD5E1; }
        .sg-badge-real { background: #DCFCE7; color: #15803D; border: 1px solid #BBF7D0; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(title: str, subtitle: str) -> None:
    """Render a clean, consistent light-mode page header."""
    st.title(title)
    st.caption(subtitle)


def severity_badge_html(level: str) -> str:
    """Return a clean light-mode HTML pill badge for severity or security level."""
    norm = level.strip().lower()
    cls = {
        "critical": "sg-badge-critical",
        "high": "sg-badge-high",
        "medium": "sg-badge-medium",
        "low": "sg-badge-low",
    }.get(norm, "sg-badge-sim")
    return f'<span class="sg-badge {cls}">{html.escape(level.upper())}</span>'


def source_badge_html(source: str) -> str:
    """Return a clean light-mode pill badge distinguishing Simulated vs Real telemetry."""
    is_real = source.strip().lower() == "real"
    cls = "sg-badge-real" if is_real else "sg-badge-sim"
    label = "REAL GPS" if is_real else "SIMULATED TELEMETRY"
    return f'<span class="sg-badge {cls}">{label}</span>'
