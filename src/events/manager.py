"""Security event lifecycle management interface (scheduled for Phase 3)."""

from dataclasses import dataclass
from typing import Protocol, Sequence


@dataclass(frozen=True)
class SecurityEvent:
    """Represents a structured security event derived from detections and telemetry."""

    event_id: str
    event_type: str
    severity: str
    timestamp_iso: str
    zone: str
    summary: str


class EventManager(Protocol):
    """Interface for creating, deduplicating, and querying security events."""

    def record_event(self, event: SecurityEvent) -> None:
        """Persist or register a new security event."""
        ...

    def list_recent_events(self, limit: int = 20) -> Sequence[SecurityEvent]:
        """Return the most recent security events."""
        ...
