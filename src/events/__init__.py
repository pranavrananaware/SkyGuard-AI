"""Security event management package."""

from src.events.manager import EventManager, SecurityEvent
from src.events.models import (
    VALID_EVENT_SEVERITIES,
    VALID_EVENT_STATUSES,
    EventFilterQuery,
    EventSeverity,
    EventStatus,
    SecurityEventRecord,
    SecurityRuleConfig,
)
from src.events.repository import EventSummaryCounts, SecurityEventRepository
from src.events.rules import (
    EVENT_TYPE_AFTER_HOURS,
    EVENT_TYPE_PERSON_RESTRICTED,
    EVENT_TYPE_POSSIBLE_LOITERING,
    EVENT_TYPE_VEHICLE_RESTRICTED,
    RuleEvaluationService,
    is_within_operating_hours,
)
from src.events.service import EventGenerationService, EventGenerationSummary

__all__ = [
    "EVENT_TYPE_AFTER_HOURS",
    "EVENT_TYPE_PERSON_RESTRICTED",
    "EVENT_TYPE_POSSIBLE_LOITERING",
    "EVENT_TYPE_VEHICLE_RESTRICTED",
    "EventFilterQuery",
    "EventGenerationService",
    "EventGenerationSummary",
    "EventManager",
    "EventSeverity",
    "EventStatus",
    "EventSummaryCounts",
    "RuleEvaluationService",
    "SecurityEvent",
    "SecurityEventRecord",
    "SecurityEventRepository",
    "SecurityRuleConfig",
    "VALID_EVENT_SEVERITIES",
    "VALID_EVENT_STATUSES",
    "is_within_operating_hours",
]
