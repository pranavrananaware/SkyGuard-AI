"""Validated Pydantic models for configurable industrial facility zones."""

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

ZoneSecurityLevel = Literal["Low", "Medium", "High", "Critical"]

VALID_ZONE_SECURITY_LEVELS: tuple[ZoneSecurityLevel, ...] = (
    "Low",
    "Medium",
    "High",
    "Critical",
)

STANDARD_ZONE_TYPES: tuple[str, ...] = (
    "Parking Area",
    "Warehouse Entrance",
    "Loading Dock",
    "North Fence",
    "South Gate",
    "Roof",
    "Restricted Area",
    "Roadside",
    "Backyard",
    "Building Entrance",
)

DEFAULT_ZONE_TYPES: tuple[str, ...] = STANDARD_ZONE_TYPES


class GPSPoint(BaseModel):
    """Represents a WGS84 GPS coordinate for future polygon geofencing."""

    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)


class FacilityZone(BaseModel):
    """Represents a configurable industrial facility zone."""

    zone_id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=128)
    zone_type: str = Field(default="General", min_length=1, max_length=64)
    description: str = Field(default="", max_length=500)
    security_level: ZoneSecurityLevel = "Medium"
    enabled: bool = True
    polygon_boundary: list[GPSPoint] | None = None
    rules_config: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str

    @field_validator("name", "zone_type")
    @classmethod
    def _strip_non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


DEFAULT_FACILITY_ZONES: tuple[dict[str, str], ...] = (
    {
        "zone_id": "zone-main-gate",
        "name": "Main Gate",
        "zone_type": "Access Gate",
        "description": "Primary vehicle and pedestrian entry checkpoint.",
        "security_level": "High",
    },
    {
        "zone_id": "zone-warehouse",
        "name": "Warehouse",
        "zone_type": "Storage / Warehouse",
        "description": "High-value inventory and storage facility interior/perimeter.",
        "security_level": "High",
    },
    {
        "zone_id": "zone-parking-area",
        "name": "Parking Area",
        "zone_type": "Parking",
        "description": "Employee and visitor vehicle parking lot.",
        "security_level": "Low",
    },
    {
        "zone_id": "zone-loading-dock",
        "name": "Loading Dock",
        "zone_type": "Loading / Logistics",
        "description": "Freight delivery and truck staging bays.",
        "security_level": "Medium",
    },
    {
        "zone_id": "zone-north-fence",
        "name": "North Fence",
        "zone_type": "Perimeter",
        "description": "Northern boundary fence line.",
        "security_level": "High",
    },
    {
        "zone_id": "zone-restricted-area",
        "name": "Restricted Area",
        "zone_type": "Restricted Area",
        "description": "Authorized-personnel-only critical infrastructure zone.",
        "security_level": "Critical",
    },
)
