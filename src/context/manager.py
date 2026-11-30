"""Situational context management interface (scheduled for Phase 3)."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class PatrolContext:
    """Holds active patrol zone, time-of-day, and operational rules."""

    patrol_id: str
    active_zone: str
    shift_mode: str
    restricted_zones: tuple[str, ...]


class ContextManager(Protocol):
    """Interface for maintaining spatio-temporal patrol context."""

    def get_current_context(self) -> PatrolContext:
        """Return the active patrol context."""
        ...

    def update_zone(self, zone_name: str) -> None:
        """Update the drone's current patrol zone."""
        ...
