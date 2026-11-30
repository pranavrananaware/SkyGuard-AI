"""Monitoring Zones configuration dashboard view."""

import sqlite3

import streamlit as st

from src.config import AppConfig
from src.context.models import STANDARD_ZONE_TYPES, VALID_ZONE_SECURITY_LEVELS
from src.context.zone_repository import FacilityZoneRepository
from src.dashboard.theme import render_page_header
from src.database.repository import SQLiteRepository
from src.vision.detector import SECURITY_RELEVANT_CLASSES


def _count_zone_rules(rules_config: dict) -> int:
    if not rules_config:
        return 0
    return sum(1 for k in ("object_classes", "confidence_threshold", "alert_severity") if rules_config.get(k))


def _risk_badge_html(level: str) -> str:
    colors = {
        "Critical": ("#FEE2E2", "#DC2626"),
        "High": ("#FFEDD5", "#EA580C"),
        "Medium": ("#FEF3C7", "#CA8A04"),
        "Low": ("#EFF6FF", "#2563EB"),
    }
    bg, fg = colors.get(level, ("#F1F5F9", "#475569"))
    return (
        f'<span style="background:{bg};color:{fg};border:1px solid {fg}33;'
        f'padding:2px 8px;border-radius:999px;font-size:0.75rem;font-weight:600;">'
        f'{level}</span>'
    )


def render_facility_zones_view(config: AppConfig) -> None:
    """Render the simplified Monitoring Zones management view."""
    render_page_header(
        "Monitoring Zones",
        "Configure locations and rules monitored by SkyGuard AI.",
    )

    db_repo = SQLiteRepository(config.sqlite_db_path)
    zone_repo = FacilityZoneRepository(db_repo)
    zone_repo.seed_default_zones()

    zones = zone_repo.list_zones()

    m1, m2, m3 = st.columns(3)
    m1.metric("Total Zones", len(zones))
    m2.metric("Monitoring Enabled", sum(1 for z in zones if z.enabled))
    m3.metric(
        "High / Critical Risk",
        sum(1 for z in zones if z.enabled and z.security_level in ("High", "Critical")),
    )

    st.divider()
    st.subheader("Configured Zones")
    if zones:
        for i in range(0, len(zones), 2):
            cols = st.columns(2)
            for col, z in zip(cols, zones[i : i + 2]):
                with col:
                    with st.container(border=True):
                        status_txt = "Enabled" if z.enabled else "Disabled"
                        rule_count = _count_zone_rules(z.rules_config)
                        st.markdown(
                            f"**{z.name}** &nbsp; {_risk_badge_html(z.security_level)}",
                            unsafe_allow_html=True,
                        )
                        st.caption(
                            f"Type: {z.zone_type}  •  Status: {status_txt}  •  "
                            f"Enabled rules: {rule_count}"
                        )
                        if z.description:
                            st.write(z.description)

                        zb1, zb2 = st.columns(2)
                        toggle_label = "Disable" if z.enabled else "Enable"
                        if zb1.button(
                            toggle_label,
                            key=f"zone_toggle_{z.zone_id}",
                            width="stretch",
                        ):
                            zone_repo.update_zone(
                                zone_id=z.zone_id,
                                name=z.name,
                                zone_type=z.zone_type,
                                description=z.description,
                                security_level=z.security_level,
                                polygon_boundary=z.polygon_boundary,
                                enabled=not z.enabled,
                                rules_config=z.rules_config,
                                metadata=z.metadata,
                            )
                            st.rerun()
                        if zb2.button(
                            "Delete",
                            key=f"zone_del_{z.zone_id}",
                            width="stretch",
                        ):
                            if zone_repo.delete_zone(z.zone_id):
                                st.rerun()
    else:
        st.info("Create monitoring zones to configure security rules.")

    st.divider()
    add_col, edit_col = st.columns(2)

    with add_col:
        st.subheader("Add Zone")
        type_choices = [*STANDARD_ZONE_TYPES, "Custom..."]
        with st.form("add_facility_zone_form", clear_on_submit=True):
            new_name = st.text_input("Zone Name", placeholder="e.g. South Gate or Fuel Depot")
            selected_type = st.selectbox("Zone Type", options=type_choices)
            custom_type = st.text_input(
                "Custom Zone Type (if 'Custom...' selected)",
                placeholder="e.g. Chemical Storage",
            )
            new_level = st.selectbox(
                "Security Level", options=list(VALID_ZONE_SECURITY_LEVELS), index=2
            )
            new_enabled = st.checkbox("Monitoring Enabled", value=True)
            new_desc = st.text_area(
                "Description",
                placeholder="Describe the physical area and access policy...",
                height=70,
            )
            with st.expander("Advanced Rules", expanded=False):
                rule_classes = st.multiselect(
                    "Target Object Classes (leave empty for all)",
                    options=list(SECURITY_RELEVANT_CLASSES),
                )
                rule_conf = st.slider("Rule Min Confidence", 0.10, 0.95, 0.50, 0.05)
                rule_sev = st.selectbox(
                    "Alert Severity Override",
                    options=["Default (by security level)", "LOW", "MEDIUM", "HIGH", "CRITICAL"],
                )

            submitted = st.form_submit_button("Save Zone", type="primary")
            if submitted:
                final_type = (
                    custom_type.strip()
                    if selected_type == "Custom..." and custom_type.strip()
                    else ("Custom" if selected_type == "Custom..." else selected_type)
                )
                rules_cfg: dict = {}
                if rule_classes:
                    rules_cfg["object_classes"] = list(rule_classes)
                if rule_conf != 0.50:
                    rules_cfg["confidence_threshold"] = float(rule_conf)
                if rule_sev != "Default (by security level)":
                    rules_cfg["alert_severity"] = rule_sev

                try:
                    created = zone_repo.create_zone(
                        name=new_name,
                        zone_type=final_type,
                        description=new_desc,
                        security_level=new_level,  # type: ignore[arg-type]
                        enabled=new_enabled,
                        rules_config=rules_cfg,
                    )
                    st.success(f"Saved monitoring zone '{created.name}' ({created.security_level}).")
                    st.rerun()
                except (ValueError, sqlite3.IntegrityError) as exc:
                    st.error(f"Could not save zone: {exc}")

    with edit_col:
        st.subheader("Edit Zone")
        if not zones:
            st.caption("No zones available to edit.")
        else:
            zone_by_label = {
                f"{z.name} ({z.security_level} · {'Enabled' if z.enabled else 'Disabled'})": z
                for z in zones
            }
            selected_label = st.selectbox(
                "Select Zone", options=list(zone_by_label.keys()), key="edit_zone_select"
            )
            target = zone_by_label[selected_label]

            with st.form("edit_facility_zone_form"):
                upd_name = st.text_input("Zone Name", value=target.name)
                type_options = list(STANDARD_ZONE_TYPES)
                if target.zone_type not in type_options:
                    type_options.append(target.zone_type)
                type_options.append("Custom...")
                upd_selected_type = st.selectbox(
                    "Zone Type",
                    options=type_options,
                    index=type_options.index(target.zone_type),
                )
                upd_custom_type = st.text_input(
                    "Custom Zone Type (if 'Custom...' selected)", value=""
                )
                upd_level = st.selectbox(
                    "Security Level",
                    options=list(VALID_ZONE_SECURITY_LEVELS),
                    index=list(VALID_ZONE_SECURITY_LEVELS).index(target.security_level),
                )
                upd_enabled = st.checkbox("Monitoring Enabled", value=target.enabled)
                upd_desc = st.text_area("Description", value=target.description, height=70)

                with st.expander("Advanced Details", expanded=False):
                    boundary_pts = len(target.polygon_boundary) if target.polygon_boundary else 0
                    st.caption(
                        f"Boundary GPS points: {boundary_pts} "
                        f"({'Configured' if boundary_pts >= 3 else 'Simulated / Not configured'})"
                    )
                    st.caption(f"Configured rules: {_count_zone_rules(target.rules_config)}")

                b1, b2 = st.columns(2)
                save_clicked = b1.form_submit_button("Save Changes", type="primary")
                delete_clicked = b2.form_submit_button("Delete Zone")

                if save_clicked:
                    final_upd_type = (
                        upd_custom_type.strip()
                        if upd_selected_type == "Custom..." and upd_custom_type.strip()
                        else ("Custom" if upd_selected_type == "Custom..." else upd_selected_type)
                    )
                    try:
                        zone_repo.update_zone(
                            zone_id=target.zone_id,
                            name=upd_name,
                            zone_type=final_upd_type,
                            description=upd_desc,
                            security_level=upd_level,  # type: ignore[arg-type]
                            polygon_boundary=target.polygon_boundary,
                            enabled=upd_enabled,
                            rules_config=target.rules_config,
                            metadata=target.metadata,
                        )
                        st.success(f"Updated zone '{upd_name}'.")
                        st.rerun()
                    except (ValueError, sqlite3.IntegrityError) as exc:
                        st.error(f"Could not update zone: {exc}")

                if delete_clicked:
                    if zone_repo.delete_zone(target.zone_id):
                        st.warning(f"Deleted zone '{target.name}'.")
                        st.rerun()
                    else:
                        st.error("Zone could not be deleted.")
