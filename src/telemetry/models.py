"""Validated Pydantic models for simulated drone telemetry."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


def _validate_iso_timestamp(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Timestamp cannot be empty.")
    try:
        datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 timestamp: {value!r}") from exc
    return cleaned


class TelemetryRecord(BaseModel):
    """Represents a drone telemetry reading persisted in SQLite."""

    telemetry_id: str = Field(min_length=1, max_length=128)
    session_id: str = Field(min_length=1, max_length=128)
    frame_id: str | None = None
    timestamp: str
    drone_id: str = Field(min_length=1, max_length=64)
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    altitude: float = Field(ge=-500.0, le=20000.0)
    speed_mps: float = Field(ge=0.0, le=100.0)
    heading_deg: float = Field(ge=0.0, lt=360.0)
    battery_pct: float = Field(ge=0.0, le=100.0)
    zone: str = Field(min_length=1, max_length=128)
    is_simulated: bool = True
    created_at: str

    @field_validator("timestamp", "created_at")
    @classmethod
    def _check_timestamps(cls, value: str) -> str:
        return _validate_iso_timestamp(value)


class Waypoint(BaseModel):
    """Defines a single waypoint along a simulated patrol route."""

    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    altitude: float = Field(ge=0.0, le=500.0)
    zone: str = Field(min_length=1, max_length=128)


class FlightRoute(BaseModel):
    """Named patrol route composed of sequential waypoints across zones."""

    route_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    base_speed_mps: float = Field(default=6.5, gt=0.0, le=30.0)
    waypoints: tuple[Waypoint, ...] = Field(min_length=2)
