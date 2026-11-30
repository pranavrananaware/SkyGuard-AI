"""Geofencing interfaces and future point-in-polygon preparation."""

from dataclasses import dataclass
from typing import Literal, Protocol, Sequence

from src.context.models import FacilityZone, GPSPoint

ZoneSource = Literal["Simulated", "Real"]


@dataclass(frozen=True)
class ZoneAssignmentResult:
    """Result of resolving a drone's zone from GPS or simulated telemetry."""

    zone_name: str
    zone_source: ZoneSource
    geofence_verified: bool
    reason: str


class GeofenceResolver(Protocol):
    """Interface for resolving facility zones from drone GPS and polygon boundaries."""

    def resolve_zone(
        self,
        latitude: float | None,
        longitude: float | None,
        is_simulated_telemetry: bool,
        fallback_zone: str,
        zones: Sequence[FacilityZone],
    ) -> ZoneAssignmentResult:
        """Determine the active zone and whether it was verified by real geofencing."""
        ...


def point_in_polygon(lat: float, lon: float, polygon: Sequence[GPSPoint]) -> bool:
    """Standard ray-casting check for whether `(lat, lon)` lies inside `polygon`."""
    if len(polygon) < 3:
        return False

    inside = False
    n = len(polygon)
    j = n - 1
    for i in range(n):
        yi, xi = polygon[i].latitude, polygon[i].longitude
        yj, xj = polygon[j].latitude, polygon[j].longitude
        intersects = ((yi > lat) != (yj > lat)) and (
            lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


class PointInPolygonGeofenceResolver:
    """Resolves zones using real GPS polygons when available, never faking verification."""

    def resolve_zone(
        self,
        latitude: float | None,
        longitude: float | None,
        is_simulated_telemetry: bool,
        fallback_zone: str,
        zones: Sequence[FacilityZone],
    ) -> ZoneAssignmentResult:
        if is_simulated_telemetry or latitude is None or longitude is None:
            return ZoneAssignmentResult(
                zone_name=fallback_zone,
                zone_source="Simulated",
                geofence_verified=False,
                reason=(
                    "Telemetry is simulated or real GPS is unavailable; "
                    "zone assignment is not geofence-verified."
                ),
            )

        for zone in zones:
            if not getattr(zone, "enabled", True):
                continue
            if zone.polygon_boundary and len(zone.polygon_boundary) >= 3:
                if point_in_polygon(latitude, longitude, zone.polygon_boundary):
                    return ZoneAssignmentResult(
                        zone_name=zone.name,
                        zone_source="Real",
                        geofence_verified=True,
                        reason=f"Real drone GPS matched polygon boundary for '{zone.name}'.",
                    )

        resolved_fallback = (fallback_zone or "").strip() or "Unknown Location"
        return ZoneAssignmentResult(
            zone_name=resolved_fallback,
            zone_source="Simulated",
            geofence_verified=False,
            reason=(
                "No facility GPS polygon boundaries matched or configured; "
                f"using unverified location '{resolved_fallback}'."
            ),
        )


def resolve_dynamic_location(
    latitude: float | None,
    longitude: float | None,
    is_simulated_telemetry: bool,
    zones: Sequence[FacilityZone],
    simulated_zone: str | None = None,
    visual_context: str | None = None,
) -> tuple[str, ZoneSource, str]:
    """Resolve location by priority: Real GPS+polygon > Simulated telemetry > Spatial > Visual > Unknown Location."""
    enabled_zones = [z for z in zones if getattr(z, "enabled", True)]

    # 1. Real drone telemetry + configured enabled GPS polygon
    if not is_simulated_telemetry and latitude is not None and longitude is not None:
        for z in enabled_zones:
            if z.polygon_boundary and len(z.polygon_boundary) >= 3:
                if point_in_polygon(latitude, longitude, z.polygon_boundary):
                    return z.name, "Real", "High (Real GPS + Polygon)"

    # 2. Simulated telemetry coordinates + polygon or simulated route zone
    if is_simulated_telemetry:
        if latitude is not None and longitude is not None:
            for z in enabled_zones:
                if z.polygon_boundary and len(z.polygon_boundary) >= 3:
                    if point_in_polygon(latitude, longitude, z.polygon_boundary):
                        return z.name, "Simulated", "Simulated (Polygon)"
        if simulated_zone and simulated_zone.strip():
            return simulated_zone.strip(), "Simulated", "Simulated (Route Telemetry)"

    # 3. Available spatial/configured zone name match
    if simulated_zone and simulated_zone.strip():
        for z in enabled_zones:
            if z.name.lower() == simulated_zone.strip().lower():
                return z.name, "Simulated", "Medium (Configured Zone)"

    # 4. Visual context match against configured enabled zones
    if visual_context and visual_context.strip():
        vc_lower = visual_context.lower()
        for z in enabled_zones:
            if z.name.lower() in vc_lower:
                return z.name, "Simulated", "Low (Visual Context)"

    # 5. Unknown Location fallback (never hardcodes Main Gate)
    return "Unknown Location", "Simulated", "Unmapped"
