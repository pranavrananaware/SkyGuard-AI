"""Patrol, facility zone, and geofencing context management package."""

from src.context.geofencing import (
    GeofenceResolver,
    PointInPolygonGeofenceResolver,
    ZoneAssignmentResult,
    ZoneSource,
    point_in_polygon,
)
from src.context.manager import ContextManager, PatrolContext
from src.context.models import (
    DEFAULT_FACILITY_ZONES,
    DEFAULT_ZONE_TYPES,
    VALID_ZONE_SECURITY_LEVELS,
    FacilityZone,
    GPSPoint,
    ZoneSecurityLevel,
)
from src.context.zone_repository import FacilityZoneRepository

__all__ = [
    "ContextManager",
    "DEFAULT_FACILITY_ZONES",
    "DEFAULT_ZONE_TYPES",
    "FacilityZone",
    "FacilityZoneRepository",
    "GPSPoint",
    "GeofenceResolver",
    "PatrolContext",
    "PointInPolygonGeofenceResolver",
    "VALID_ZONE_SECURITY_LEVELS",
    "ZoneAssignmentResult",
    "ZoneSecurityLevel",
    "ZoneSource",
    "point_in_polygon",
]
