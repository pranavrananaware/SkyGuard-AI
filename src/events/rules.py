"""Deterministic, explainable security rule evaluation and incident consolidation logic."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import math
from typing import Sequence
from zoneinfo import ZoneInfo

from src.context.models import FacilityZone
from src.database.models import FrameWithDetections, ObjectDetection
from src.events.models import SecurityEventRecord, SecurityRuleConfig, ZoneSource
from src.vision.detector import compute_box_iou

EVENT_TYPE_PERSON_RESTRICTED = "PERSON_IN_RESTRICTED_ZONE"
EVENT_TYPE_VEHICLE_RESTRICTED = "VEHICLE_IN_RESTRICTED_ZONE"
EVENT_TYPE_AFTER_HOURS = "AFTER_HOURS_PRESENCE"
EVENT_TYPE_POSSIBLE_LOITERING = "POSSIBLE_LOITERING"


def parse_timestamp_utc(value: str | None) -> datetime | None:
    """Safely parse an ISO-8601 timestamp into a timezone-aware UTC datetime."""
    if not value or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def is_within_operating_hours(
    utc_dt: datetime,
    start_hhmm: str,
    end_hhmm: str,
    tz_name: str,
) -> bool:
    """Check whether `utc_dt` falls within `[start_hhmm, end_hhmm)` in `tz_name`."""
    local_dt = utc_dt.astimezone(ZoneInfo(tz_name))
    cur_min = local_dt.hour * 60 + local_dt.minute
    sh, sm = (int(x) for x in start_hhmm.split(":"))
    eh, em = (int(x) for x in end_hhmm.split(":"))
    start_min = sh * 60 + sm
    end_min = eh * 60 + em

    if start_min == end_min:
        return True
    if start_min < end_min:
        return start_min <= cur_min < end_min
    return cur_min >= start_min or cur_min < end_min


def _deterministic_event_id(
    session_id: str,
    event_type: str,
    zone: str,
    frame_ids: list[str],
    extra_key: str = "",
) -> str:
    payload = (
        f"{session_id}|{event_type}|{zone.strip().lower()}|"
        f"{','.join(sorted(set(frame_ids)))}|{extra_key}"
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:20]
    return f"evt-{digest}"


def _pick_evidence_image(items: list[FrameWithDetections]) -> str | None:
    for item in items:
        if item.frame.annotated_image_path:
            return item.frame.annotated_image_path
    for item in items:
        if item.frame.image_path:
            return item.frame.image_path
    return None


def _box_center_distance(
    box_a: tuple[float, float, float, float],
    box_b: tuple[float, float, float, float],
) -> float:
    ax = (box_a[0] + box_a[2]) / 2.0
    ay = (box_a[1] + box_a[3]) / 2.0
    bx = (box_b[0] + box_b[2]) / 2.0
    by = (box_b[1] + box_b[3]) / 2.0
    return math.hypot(ax - bx, ay - by)


@dataclass
class _OpenIncident:
    event_type: str
    zone: str
    object_class: str
    track_id: int | None
    triggered_rule: str
    threshold_used: float
    first_dt: datetime | None
    last_dt: datetime | None
    start_timestamp: str
    end_timestamp: str
    last_bbox: tuple[float, float, float, float] | None
    items: list[FrameWithDetections] = field(default_factory=list)
    frame_ids: list[str] = field(default_factory=list)
    detection_ids: list[str] = field(default_factory=list)
    confidence_scores: list[float] = field(default_factory=list)
    occurrence_count: int = 0

    def add_observation(
        self,
        item: FrameWithDetections,
        det: ObjectDetection,
        dt: datetime | None,
    ) -> None:
        if item.frame.frame_id not in self.frame_ids:
            self.items.append(item)
            self.frame_ids.append(item.frame.frame_id)
        self.detection_ids.append(det.detection_id)
        self.confidence_scores.append(round(det.confidence, 4))
        self.occurrence_count += 1
        self.last_bbox = det.bbox
        if dt is not None:
            if self.first_dt is None or dt < self.first_dt:
                self.first_dt = dt
                self.start_timestamp = item.frame.timestamp
            if self.last_dt is None or dt >= self.last_dt:
                self.last_dt = dt
                self.end_timestamp = item.frame.timestamp
        else:
            self.end_timestamp = item.frame.timestamp


class RuleEvaluationService:
    """Evaluates deterministic security rules and consolidates repeat detections into incidents."""

    def __init__(
        self,
        rule_config: SecurityRuleConfig | None = None,
        zones: Sequence[FacilityZone] | None = None,
    ) -> None:
        self.config = rule_config or SecurityRuleConfig()
        self.zone_map: dict[str, FacilityZone] = (
            {z.name.strip().lower(): z for z in zones}
            if zones is not None
            else {}
        )

    def _matches_open_incident(
        self,
        inc: _OpenIncident,
        event_type: str,
        zone: str,
        object_class: str,
        det: ObjectDetection,
        frame_id: str,
        frame_dt: datetime | None,
    ) -> bool:
        if (
            inc.event_type != event_type
            or inc.zone.strip().lower() != zone.strip().lower()
            or inc.object_class.lower() != object_class.lower()
        ):
            return False

        # Never merge two detections from the same frame unless they share the exact same track_id
        if frame_id in inc.frame_ids and (det.track_id is None or det.track_id != inc.track_id):
            return False

        # Check temporal gap for reopening after disappearance
        if frame_dt is not None and inc.last_dt is not None:
            gap_sec = (frame_dt - inc.last_dt).total_seconds()
            if gap_sec > self.config.incident_reopen_gap_sec:
                return False

        # Primary association: persistent ByteTrack track_id
        if det.track_id is not None:
            return inc.track_id == det.track_id

        # Fallback when track_id is unavailable: only match un-tracked incidents
        if inc.track_id is not None:
            return False

        if det.bbox is not None and inc.last_bbox is not None:
            iou = compute_box_iou(det.bbox, inc.last_bbox)
            if iou >= self.config.fallback_spatial_iou_threshold:
                return True
            return _box_center_distance(det.bbox, inc.last_bbox) <= 200.0

        # Metadata-only detections without bbox: consolidate only when close in time
        return True

    def evaluate_session(
        self,
        session_id: str,
        frames_with_detections: list[FrameWithDetections],
        now_iso: str | None = None,
        zone_source: ZoneSource = "Simulated",
    ) -> list[SecurityEventRecord]:
        """Run all configured security rules on a session's frames and detections."""
        if not frames_with_detections:
            return []

        created_ts = now_iso or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        restricted_set = {z.strip().lower() for z in self.config.restricted_zones}
        vehicle_set = {v.strip().lower() for v in self.config.vehicle_classes}
        loitering_set = {c.strip().lower() for c in self.config.loitering_target_classes}

        ordered_items = sorted(
            frames_with_detections,
            key=lambda it: (
                parse_timestamp_utc(it.frame.timestamp)
                or datetime.min.replace(tzinfo=timezone.utc),
                it.frame.frame_number,
            ),
        )

        incidents: list[_OpenIncident] = []
        active_by_key: dict[tuple[str, str, str], list[_OpenIncident]] = defaultdict(list)

        def _record_trigger(
            event_type: str,
            triggered_rule: str,
            threshold_used: float,
            item: FrameWithDetections,
            det: ObjectDetection,
            frame_dt: datetime | None,
        ) -> None:
            cls_lower = det.object_label.strip().lower()
            key = (event_type, item.frame.zone.strip().lower(), cls_lower)
            candidates = active_by_key[key]
            matched: _OpenIncident | None = None
            for cand in reversed(candidates):
                if self._matches_open_incident(
                    cand,
                    event_type=event_type,
                    zone=item.frame.zone,
                    object_class=cls_lower,
                    det=det,
                    frame_id=item.frame.frame_id,
                    frame_dt=frame_dt,
                ):
                    matched = cand
                    break

            if matched is None:
                matched = _OpenIncident(
                    event_type=event_type,
                    zone=item.frame.zone,
                    object_class=det.object_label.strip(),
                    track_id=det.track_id,
                    triggered_rule=triggered_rule,
                    threshold_used=threshold_used,
                    first_dt=frame_dt,
                    last_dt=frame_dt,
                    start_timestamp=item.frame.timestamp,
                    end_timestamp=item.frame.timestamp,
                    last_bbox=det.bbox,
                )
                incidents.append(matched)
                candidates.append(matched)

            matched.add_observation(item, det, frame_dt)

        # Evaluate per-frame rules and consolidate into incidents
        for item in ordered_items:
            frame = item.frame
            dets = [
                d for d in item.detections if not d.attributes.get("uncertain", False)
            ]
            if not dets or not frame.zone or not frame.zone.strip():
                continue

            zone_lower = frame.zone.strip().lower()
            zone_obj = self.zone_map.get(zone_lower)
            if zone_obj is not None and not getattr(zone_obj, "enabled", True):
                # Disabled zones must not generate zone-specific alerts
                continue
            if zone_lower in ("unknown location", "unmapped area", "unknown / not configured"):
                is_restricted = False
            elif zone_obj is not None:
                is_restricted = (
                    zone_obj.security_level in ("High", "Critical")
                    or zone_lower in restricted_set
                )
            else:
                is_restricted = zone_lower in restricted_set
            frame_dt = parse_timestamp_utc(frame.timestamp)

            zone_rules = getattr(zone_obj, "rules_config", {}) if zone_obj is not None else {}
            if zone_rules.get("enabled") is False:
                continue
            zone_classes = (
                {str(c).strip().lower() for c in zone_rules["object_classes"]}
                if isinstance(zone_rules.get("object_classes"), (list, tuple)) and zone_rules["object_classes"]
                else None
            )
            zone_conf_override = (
                float(zone_rules["confidence_threshold"])
                if zone_rules.get("confidence_threshold") is not None
                else None
            )

            # 1. Person in Restricted Zone
            if is_restricted and (zone_classes is None or "person" in zone_classes):
                p_thresh = (
                    zone_conf_override
                    if zone_conf_override is not None
                    else self.config.person_confidence_threshold
                )
                for d in dets:
                    if (
                        d.object_label.lower() == "person"
                        and d.confidence >= p_thresh
                    ):
                        _record_trigger(
                            event_type=EVENT_TYPE_PERSON_RESTRICTED,
                            triggered_rule="Person in Restricted Zone",
                            threshold_used=p_thresh,
                            item=item,
                            det=d,
                            frame_dt=frame_dt,
                        )

            # 2. Vehicle in Restricted Zone
            if is_restricted:
                v_thresh = (
                    zone_conf_override
                    if zone_conf_override is not None
                    else self.config.vehicle_confidence_threshold
                )
                for d in dets:
                    lbl_lower = d.object_label.lower()
                    if (
                        lbl_lower in vehicle_set
                        and (zone_classes is None or lbl_lower in zone_classes)
                        and d.confidence >= v_thresh
                    ):
                        _record_trigger(
                            event_type=EVENT_TYPE_VEHICLE_RESTRICTED,
                            triggered_rule="Vehicle in Restricted Zone",
                            threshold_used=v_thresh,
                            item=item,
                            det=d,
                            frame_dt=frame_dt,
                        )

            # 3. After-Hours Presence
            if frame_dt is not None:
                in_hours = is_within_operating_hours(
                    frame_dt,
                    self.config.operating_hours_start,
                    self.config.operating_hours_end,
                    self.config.operating_timezone,
                )
                if not in_hours:
                    target_classes = vehicle_set | {"person"}
                    for d in dets:
                        if (
                            d.object_label.lower() in target_classes
                            and d.confidence >= self.config.after_hours_confidence_threshold
                        ):
                            _record_trigger(
                                event_type=EVENT_TYPE_AFTER_HOURS,
                                triggered_rule="After-Hours Presence",
                                threshold_used=self.config.after_hours_confidence_threshold,
                                item=item,
                                det=d,
                                frame_dt=frame_dt,
                            )

        events: list[SecurityEventRecord] = []
        schedule_txt = (
            f"{self.config.operating_hours_start}–{self.config.operating_hours_end} "
            f"{self.config.operating_timezone}"
        )
        for inc in incidents:
            min_conf = min(inc.confidence_scores)
            max_conf = max(inc.confidence_scores)
            latest_conf = inc.confidence_scores[-1]
            duration_sec = (
                round((inc.last_dt - inc.first_dt).total_seconds(), 2)
                if inc.first_dt is not None and inc.last_dt is not None
                else 0.0
            )
            track_txt = (
                f"Track #{inc.track_id} (algorithmic ByteTrack association)"
                if inc.track_id is not None
                else "No track ID (spatial/temporal consolidation)"
            )
            conf_txt = (
                f"{latest_conf:.2f} (range {min_conf:.2f}–{max_conf:.2f})"
                if len(inc.confidence_scores) > 1
                else f"{latest_conf:.2f}"
            )

            zone_obj_fin = self.zone_map.get(inc.zone.strip().lower())
            zone_rules_fin = getattr(zone_obj_fin, "rules_config", {}) if zone_obj_fin is not None else {}
            custom_sev = zone_rules_fin.get("alert_severity")

            if inc.event_type == EVENT_TYPE_PERSON_RESTRICTED:
                if custom_sev in ("LOW", "MEDIUM", "HIGH", "CRITICAL"):
                    severity = str(custom_sev)
                elif zone_obj_fin is not None and zone_obj_fin.security_level == "Critical":
                    severity = "CRITICAL"
                else:
                    severity = "HIGH"
                title = (
                    f"Person detected ({inc.occurrence_count}x) — "
                    f"{zone_source} Zone: {inc.zone}"
                )
            elif inc.event_type == EVENT_TYPE_VEHICLE_RESTRICTED:
                if custom_sev in ("LOW", "MEDIUM", "HIGH", "CRITICAL"):
                    severity = str(custom_sev)
                elif zone_obj_fin is not None and zone_obj_fin.security_level == "Critical":
                    severity = "HIGH"
                else:
                    severity = "MEDIUM"
                title = (
                    f"Vehicle ({inc.object_class}, {inc.occurrence_count}x) — "
                    f"{zone_source} Zone: {inc.zone}"
                )
            else:
                severity = "HIGH"
                title = (
                    f"After-hours {inc.object_class} ({inc.occurrence_count}x) — "
                    f"{zone_source} Zone: {inc.zone}"
                )

            extra_key = (
                f"{inc.object_class.lower()}|t{inc.track_id}"
                if inc.track_id is not None
                else f"{inc.object_class.lower()}|{inc.detection_ids[0]}"
            )
            explanation = (
                f"Object: {inc.object_class} | Occurrences: {inc.occurrence_count} | "
                f"First seen: {inc.start_timestamp} | Last seen: {inc.end_timestamp} | "
                f"AI confidence: {conf_txt} (threshold >= {inc.threshold_used:.2f}) | "
                f"{zone_source} Zone: {inc.zone} | Tracking: {track_txt} | "
                f"Schedule: {schedule_txt} | Rule triggered: {inc.triggered_rule}. "
                f"Note: Zone and timestamps are {zone_source.lower()} unless live drone telemetry is connected, "
                "which does not verify a real-world restricted-zone intrusion."
            )
            events.append(
                SecurityEventRecord(
                    event_id=_deterministic_event_id(
                        session_id,
                        inc.event_type,
                        inc.zone,
                        inc.frame_ids,
                        extra_key=extra_key,
                    ),
                    session_id=session_id,
                    event_type=inc.event_type,
                    severity=severity,  # type: ignore[arg-type]
                    title=title,
                    explanation=explanation,
                    zone=inc.zone,
                    start_timestamp=inc.start_timestamp,
                    end_timestamp=inc.end_timestamp,
                    duration_sec=duration_sec,
                    frame_ids=inc.frame_ids,
                    detection_ids=inc.detection_ids,
                    object_labels=[inc.object_class],
                    confidence_scores=inc.confidence_scores,
                    triggered_rule=inc.triggered_rule,
                    evidence_image_path=_pick_evidence_image(inc.items),
                    zone_source=zone_source,
                    occurrence_count=inc.occurrence_count,
                    object_class=inc.object_class,
                    track_id=inc.track_id,
                    timestamp_source=zone_source,
                    created_at=created_ts,
                    status="NEW",
                )
            )

        # 4. Possible Loitering (multi-frame zone aggregation without identity tracking)
        by_zone: dict[str, list[tuple[datetime, FrameWithDetections, list[ObjectDetection]]]] = (
            defaultdict(list)
        )
        for item in ordered_items:
            frame = item.frame
            if not frame.zone or not frame.zone.strip():
                continue
            dt = parse_timestamp_utc(frame.timestamp)
            if dt is None:
                continue
            matched_dets = [
                d
                for d in item.detections
                if not d.attributes.get("uncertain", False)
                and d.object_label.lower() in loitering_set
                and d.confidence >= self.config.loitering_confidence_threshold
            ]
            if matched_dets:
                by_zone[frame.zone.strip()].append((dt, item, matched_dets))

        for zone_name, entries in by_zone.items():
            if len(entries) < self.config.loitering_min_observations:
                continue
            entries.sort(key=lambda x: x[0])
            start_dt = entries[0][0]
            end_dt = entries[-1][0]
            duration_sec = round((end_dt - start_dt).total_seconds(), 2)
            if duration_sec < self.config.loitering_min_duration_sec:
                continue

            all_items = [e[1] for e in entries]
            all_dets = [d for e in entries for d in e[2]]
            frame_ids = [it.frame.frame_id for it in all_items]
            is_restricted = zone_name.lower() in restricted_set

            labels_str = ", ".join(sorted({d.object_label for d in all_dets}))
            max_conf = max(d.confidence for d in all_dets)
            min_conf = min(d.confidence for d in all_dets)
            events.append(
                SecurityEventRecord(
                    event_id=_deterministic_event_id(
                        session_id, EVENT_TYPE_POSSIBLE_LOITERING, zone_name, frame_ids
                    ),
                    session_id=session_id,
                    event_type=EVENT_TYPE_POSSIBLE_LOITERING,
                    severity="CRITICAL" if is_restricted else "MEDIUM",
                    title=f"Possible loitering ({len(entries)} frames) — {zone_source} Zone: {zone_name}",
                    explanation=(
                        f"Detected object(s): {labels_str} | Occurrences: {len(all_dets)} | "
                        f"First seen: {entries[0][1].frame.timestamp} | Last seen: {entries[-1][1].frame.timestamp} | "
                        f"AI confidence: {max_conf:.2f} (range {min_conf:.2f}–{max_conf:.2f}) | "
                        f"{zone_source} Zone: {zone_name} | Schedule: {schedule_txt} | "
                        f"Rule: Possible Loitering ({len(entries)} observations across {duration_sec:.1f}s; "
                        f"thresholds >= {self.config.loitering_min_observations} over >= {self.config.loitering_min_duration_sec:.0f}s). "
                        f"Note: Current YOLO detections do not establish individual identity, "
                        f"and zone and timestamps are {zone_source.lower()} unless live drone telemetry is connected."
                    ),
                    zone=zone_name,
                    start_timestamp=entries[0][1].frame.timestamp,
                    end_timestamp=entries[-1][1].frame.timestamp,
                    duration_sec=duration_sec,
                    frame_ids=frame_ids,
                    detection_ids=[d.detection_id for d in all_dets],
                    object_labels=sorted({d.object_label for d in all_dets}),
                    confidence_scores=[round(d.confidence, 4) for d in all_dets],
                    triggered_rule="Possible Loitering",
                    evidence_image_path=_pick_evidence_image(all_items),
                    zone_source=zone_source,
                    occurrence_count=len(all_dets),
                    object_class=labels_str,
                    timestamp_source=zone_source,
                    created_at=created_ts,
                    status="NEW",
                )
            )

        return events


@dataclass(frozen=True)
class ConsolidatedSecurityIncident:
    """Derived incident grouping multiple rule categories for the same ongoing object/zone."""

    incident_key: str
    session_id: str
    zone: str
    object_class: str
    track_id: int | None
    matching_method: str
    severity: str
    rule_categories: tuple[str, ...]
    first_seen: str
    last_seen: str
    occurrence_count: int
    confidence_min: float
    confidence_max: float
    frame_ids: tuple[str, ...]
    detection_ids: tuple[str, ...]
    source_event_ids: tuple[str, ...]
    timestamp_source: str


_SEVERITY_RANK: dict[str, int] = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}


def consolidate_security_incidents(
    events: list[SecurityEventRecord],
    gap_sec: float = 30.0,
) -> list[ConsolidatedSecurityIncident]:
    """Group related rule-trigger events for the same object/zone/window without altering DB rows."""
    if not events:
        return []

    ordered = sorted(
        events,
        key=lambda e: (
            e.session_id,
            parse_timestamp_utc(e.start_timestamp) or datetime.min.replace(tzinfo=timezone.utc),
            e.event_id,
        ),
    )

    groups: list[dict[str, object]] = []
    for ev in ordered:
        obj_cls = (ev.object_class or (ev.object_labels[0] if ev.object_labels else "")).strip().lower()
        ev_start = parse_timestamp_utc(ev.start_timestamp)
        ev_end = parse_timestamp_utc(ev.end_timestamp) or ev_start

        matched: dict[str, object] | None = None
        for g in reversed(groups):
            if g["session_id"] != ev.session_id:
                continue
            if str(g["zone"]).strip().lower() != ev.zone.strip().lower():
                continue
            if str(g["object_class"]).lower() != obj_cls:
                continue
            if ev.track_id is not None and g["track_id"] is not None:
                if ev.track_id != g["track_id"]:
                    continue
            elif ev.track_id != g["track_id"]:
                continue

            g_last_dt = g["last_dt"]
            if ev_start is not None and isinstance(g_last_dt, datetime):
                if (ev_start - g_last_dt).total_seconds() > gap_sec:
                    continue
            # Also require overlapping frames or close temporal proximity when un-tracked
            if ev.track_id is None:
                g_frames = set(g["frame_ids"])  # type: ignore[arg-type]
                if not g_frames.intersection(ev.frame_ids):
                    continue
            matched = g
            break

        if matched is None:
            method = (
                "ByteTrack ID (algorithmic association)"
                if ev.track_id is not None
                else "Spatial/Frame-Overlap Fallback"
            )
            groups.append(
                {
                    "session_id": ev.session_id,
                    "zone": ev.zone,
                    "object_class": obj_cls or "unknown",
                    "track_id": ev.track_id,
                    "matching_method": method,
                    "severity": ev.severity,
                    "rules": [ev.event_type],
                    "first_seen": ev.start_timestamp,
                    "last_seen": ev.end_timestamp,
                    "last_dt": ev_end,
                    "occ": ev.occurrence_count,
                    "confs": list(ev.confidence_scores),
                    "frame_ids": list(ev.frame_ids),
                    "detection_ids": list(ev.detection_ids),
                    "event_ids": [ev.event_id],
                    "ts_source": ev.timestamp_source,
                }
            )
        else:
            if _SEVERITY_RANK.get(ev.severity, 0) > _SEVERITY_RANK.get(str(matched["severity"]), 0):
                matched["severity"] = ev.severity
            rules_list: list[str] = matched["rules"]  # type: ignore[assignment]
            if ev.event_type not in rules_list:
                rules_list.append(ev.event_type)
            matched["occ"] = max(int(matched["occ"]), ev.occurrence_count)  # type: ignore[arg-type]
            matched["confs"].extend(ev.confidence_scores)  # type: ignore[attr-defined]
            for fid in ev.frame_ids:
                if fid not in matched["frame_ids"]:  # type: ignore[operator]
                    matched["frame_ids"].append(fid)  # type: ignore[attr-defined]
            for did in ev.detection_ids:
                if did not in matched["detection_ids"]:  # type: ignore[operator]
                    matched["detection_ids"].append(did)  # type: ignore[attr-defined]
            matched["event_ids"].append(ev.event_id)  # type: ignore[attr-defined]
            if ev_end is not None and (
                matched["last_dt"] is None or ev_end >= matched["last_dt"]  # type: ignore[operator]
            ):
                matched["last_dt"] = ev_end
                matched["last_seen"] = ev.end_timestamp

    incidents: list[ConsolidatedSecurityIncident] = []
    for idx, g in enumerate(groups, start=1):
        confs: list[float] = g["confs"]  # type: ignore[assignment]
        incidents.append(
            ConsolidatedSecurityIncident(
                incident_key=f"inc-{idx:03d}",
                session_id=str(g["session_id"]),
                zone=str(g["zone"]),
                object_class=str(g["object_class"]),
                track_id=g["track_id"],  # type: ignore[arg-type]
                matching_method=str(g["matching_method"]),
                severity=str(g["severity"]),
                rule_categories=tuple(g["rules"]),  # type: ignore[arg-type]
                first_seen=str(g["first_seen"]),
                last_seen=str(g["last_seen"]),
                occurrence_count=int(g["occ"]),  # type: ignore[arg-type]
                confidence_min=round(min(confs), 4) if confs else 0.0,
                confidence_max=round(max(confs), 4) if confs else 0.0,
                frame_ids=tuple(g["frame_ids"]),  # type: ignore[arg-type]
                detection_ids=tuple(g["detection_ids"]),  # type: ignore[arg-type]
                source_event_ids=tuple(g["event_ids"]),  # type: ignore[arg-type]
                timestamp_source=str(g["ts_source"]),
            )
        )
    return incidents

