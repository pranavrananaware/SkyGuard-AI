"""Security alert evaluation and dispatch interface (scheduled for Phase 3)."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class SecurityAlert:
    """Represents a triggered security alert awaiting operator review."""

    alert_id: str
    event_id: str
    priority: str
    message: str
    acknowledged: bool = False


class AlertEngine(Protocol):
    """Interface for evaluating alert rules and dispatching notifications."""

    def evaluate(self, event_id: str) -> SecurityAlert | None:
        """Evaluate whether an event should trigger a security alert."""
        ...
