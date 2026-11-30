"""Incident deduplication and escalation engine for Aegis Crowd Safety."""

from backend.incidents.dedup_and_escalation import (
    DedupResult,
    EscalationAction,
    EscalationEngine,
    EscalationLevel,
    IncidentDeduplicator,
    haversine_distance_m,
)

__all__ = [
    "DedupResult",
    "EscalationAction",
    "EscalationEngine",
    "EscalationLevel",
    "IncidentDeduplicator",
    "haversine_distance_m",
]
