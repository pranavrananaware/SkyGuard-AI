"""Deterministic drone telemetry simulator for SkyGuard AI."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
from typing import Protocol

from src.telemetry.models import FlightRoute, TelemetryRecord, Waypoint


@dataclass(frozen=True)
class TelemetryPacket:
    """Represents a single simulated drone telemetry reading."""

    timestamp_iso: str
    latitude: float
    longitude: float
    altitude_m: float
    speed_mps: float
    battery_pct: float
    heading_deg: float
    zone: str = "Unknown Location"
    is_simulated: bool = True


class TelemetrySimulator(Protocol):
    """Interface for generating or replaying drone patrol telemetry."""

    def start_patrol(self, route_id: str) -> None:
        """Initialize a simulated drone patrol along a named route."""
        ...

    def next_packet(self) -> TelemetryPacket:
        """Return the next telemetry packet in the active patrol."""
        ...


SIMULATED_ROUTES: dict[str, FlightRoute] = {
    "unmapped": FlightRoute(
        route_id="unmapped",
        name="No Simulated Zone (AI Scene Understanding Only)",
        base_speed_mps=5.0,
        waypoints=(
            Waypoint(latitude=0.0, longitude=0.0, altitude=35.0, zone="Unknown / Not Configured"),
            Waypoint(latitude=0.0, longitude=0.0, altitude=35.0, zone="Unknown / Not Configured"),
        ),
    ),
    "perimeter_alpha": FlightRoute(
        route_id="perimeter_alpha",
        name="[SIMULATED] Perimeter Alpha (Main Gate -> Warehouse -> Parking)",
        base_speed_mps=6.5,
        waypoints=(
            Waypoint(latitude=37.77490, longitude=-122.41940, altitude=35.0, zone="Main Gate"),
            Waypoint(latitude=37.77520, longitude=-122.41880, altitude=38.0, zone="Warehouse"),
            Waypoint(latitude=37.77460, longitude=-122.41830, altitude=40.0, zone="Parking Area"),
            Waypoint(latitude=37.77440, longitude=-122.41910, altitude=36.0, zone="Service Road"),
        ),
    ),
    "perimeter_bravo": FlightRoute(
        route_id="perimeter_bravo",
        name="[SIMULATED] Perimeter Bravo (North Fence -> Loading Dock -> Main Gate)",
        base_speed_mps=5.5,
        waypoints=(
            Waypoint(latitude=37.77600, longitude=-122.41980, altitude=42.0, zone="North Fence"),
            Waypoint(latitude=37.77550, longitude=-122.41890, altitude=34.0, zone="Loading Dock"),
            Waypoint(latitude=37.77495, longitude=-122.41935, altitude=32.0, zone="Main Gate"),
        ),
    ),
}


def _compute_heading_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute compass bearing in degrees [0, 360) from point 1 to point 2."""
    d_lon = math.radians(lon2 - lon1)
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    x = math.sin(d_lon) * math.cos(phi2)
    y = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(d_lon)
    bearing = (math.degrees(math.atan2(x, y)) + 360.0) % 360.0
    return round(bearing, 2)


class DeterministicTelemetrySimulator:
    """Generates smooth, reproducible simulated telemetry along a configured route."""

    def __init__(
        self,
        drone_id: str = "DRONE-SIM-01",
        route_id: str = "perimeter_alpha",
        start_time: datetime | None = None,
        step_interval_sec: float = 2.0,
    ) -> None:
        self.drone_id = drone_id
        self.step_interval_sec = max(0.1, float(step_interval_sec))
        self.start_time = start_time or datetime.now(timezone.utc)
        self._step_index = 0
        self._route: FlightRoute = SIMULATED_ROUTES["perimeter_alpha"]
        self.start_patrol(route_id)

    def start_patrol(self, route_id: str) -> None:
        """Reset simulation state along the selected named route."""
        if route_id not in SIMULATED_ROUTES:
            available = ", ".join(sorted(SIMULATED_ROUTES))
            raise ValueError(f"Unknown route_id {route_id!r}. Available: {available}")
        self._route = SIMULATED_ROUTES[route_id]
        self._step_index = 0

    def packet_at(self, elapsed_sec: float, total_duration_sec: float = 60.0) -> TelemetryPacket:
        """Compute deterministic telemetry at `elapsed_sec` along the route."""
        waypoints = self._route.waypoints
        num_segments = len(waypoints)
        safe_duration = max(total_duration_sec, 1.0)
        progress = (max(0.0, elapsed_sec) / safe_duration) % 1.0
        scaled = progress * num_segments
        seg_idx = int(scaled) % num_segments
        local_t = scaled - int(scaled)

        wp_start = waypoints[seg_idx]
        wp_end = waypoints[(seg_idx + 1) % num_segments]

        lat = wp_start.latitude + (wp_end.latitude - wp_start.latitude) * local_t
        lon = wp_start.longitude + (wp_end.longitude - wp_start.longitude) * local_t
        alt = wp_start.altitude + (wp_end.altitude - wp_start.altitude) * local_t
        heading = _compute_heading_deg(
            wp_start.latitude, wp_start.longitude, wp_end.latitude, wp_end.longitude
        )
        zone = wp_start.zone if local_t < 0.5 else wp_end.zone
        speed = round(self._route.base_speed_mps, 2)
        battery = max(15.0, round(98.0 - (elapsed_sec * 0.08), 2))
        ts = (self.start_time + timedelta(seconds=elapsed_sec)).strftime("%Y-%m-%dT%H:%M:%SZ")

        return TelemetryPacket(
            timestamp_iso=ts,
            latitude=round(lat, 6),
            longitude=round(lon, 6),
            altitude_m=round(alt, 2),
            speed_mps=speed,
            battery_pct=battery,
            heading_deg=heading,
            zone=zone,
            is_simulated=True,
        )

    def next_packet(self) -> TelemetryPacket:
        """Advance by `step_interval_sec` and return the next telemetry packet."""
        elapsed = self._step_index * self.step_interval_sec
        self._step_index += 1
        return self.packet_at(elapsed_sec=elapsed)

    def build_record(
        self,
        telemetry_id: str,
        session_id: str,
        frame_id: str,
        elapsed_sec: float,
        total_duration_sec: float,
        created_at: str,
    ) -> TelemetryRecord:
        """Create a validated `TelemetryRecord` for a specific ingested frame."""
        pkt = self.packet_at(elapsed_sec=elapsed_sec, total_duration_sec=total_duration_sec)
        return TelemetryRecord(
            telemetry_id=telemetry_id,
            session_id=session_id,
            frame_id=frame_id,
            timestamp=pkt.timestamp_iso,
            drone_id=self.drone_id,
            latitude=pkt.latitude,
            longitude=pkt.longitude,
            altitude=pkt.altitude_m,
            speed_mps=pkt.speed_mps,
            heading_deg=pkt.heading_deg,
            battery_pct=pkt.battery_pct,
            zone=pkt.zone,
            is_simulated=True,
            created_at=created_at,
        )
