"""Incident lifecycle state machine and manager."""

from __future__ import annotations

from dataclasses import asdict
from enum import Enum
from typing import Any

from .evidence import ChainOfCustodyRecord
from .events import SecurityEvent, utc_now_iso
from .storage import GhostBrainStorage


class IncidentState(str, Enum):
    DETECTED = "DETECTED"
    VALIDATING = "VALIDATING"
    VALIDATED = "VALIDATED"
    INVESTIGATING = "INVESTIGATING"
    ASSESSED = "ASSESSED"
    CONTAINMENT_PENDING = "CONTAINMENT_PENDING"
    CONTAINED = "CONTAINED"
    RECOVERY_PENDING = "RECOVERY_PENDING"
    RESOLVED = "RESOLVED"
    DISMISSED = "DISMISSED"
    FAILED = "FAILED"


ALLOWED_TRANSITIONS: dict[IncidentState, frozenset[IncidentState]] = {
    IncidentState.DETECTED: frozenset({
        IncidentState.VALIDATING, IncidentState.DISMISSED, IncidentState.FAILED
    }),
    IncidentState.VALIDATING: frozenset({
        IncidentState.VALIDATED, IncidentState.DISMISSED, IncidentState.FAILED
    }),
    IncidentState.VALIDATED: frozenset({
        IncidentState.INVESTIGATING, IncidentState.ASSESSED, IncidentState.DISMISSED, IncidentState.FAILED
    }),
    IncidentState.INVESTIGATING: frozenset({
        IncidentState.ASSESSED, IncidentState.FAILED
    }),
    IncidentState.ASSESSED: frozenset({
        IncidentState.INVESTIGATING,
        IncidentState.CONTAINMENT_PENDING,
        IncidentState.RECOVERY_PENDING,
        IncidentState.RESOLVED,
        IncidentState.DISMISSED,
        IncidentState.FAILED,
    }),
    IncidentState.CONTAINMENT_PENDING: frozenset({
        IncidentState.CONTAINED, IncidentState.INVESTIGATING, IncidentState.RESOLVED, IncidentState.FAILED
    }),
    IncidentState.CONTAINED: frozenset({
        IncidentState.RECOVERY_PENDING, IncidentState.RESOLVED, IncidentState.INVESTIGATING
    }),
    IncidentState.RECOVERY_PENDING: frozenset({
        IncidentState.RESOLVED, IncidentState.INVESTIGATING, IncidentState.FAILED
    }),
    IncidentState.RESOLVED: frozenset(),
    IncidentState.DISMISSED: frozenset(),
    IncidentState.FAILED: frozenset({IncidentState.VALIDATING, IncidentState.INVESTIGATING}),
}


class InvalidStateTransitionError(ValueError):
    """Raised when an incident state transition violates the lifecycle state machine."""


class IncidentManager:
    """Manages persistent GhostBrain incidents and state transitions."""

    def __init__(self, storage: GhostBrainStorage) -> None:
        self.storage = storage

    def create_incident(self, incident_id: str, exam_id: str, *, reason: str = "initial_detection") -> dict[str, Any]:
        now = utc_now_iso()
        self.storage.create_incident(incident_id, exam_id, IncidentState.DETECTED.value, now, reason)
        rec = self.storage.get_incident(incident_id)
        assert rec is not None
        return rec

    def transition(
        self,
        incident_id: str,
        to_state: IncidentState,
        *,
        reason: str,
        last_error: str | None = None,
    ) -> dict[str, Any]:
        inc = self.storage.get_incident(incident_id)
        if inc is None:
            raise KeyError(f"Unknown incident_id: {incident_id}")
        current = IncidentState(inc["state"])
        if to_state not in ALLOWED_TRANSITIONS[current]:
            raise InvalidStateTransitionError(
                f"Cannot transition incident {incident_id} from {current.value} to {to_state.value}."
            )
        self.storage.update_incident_state(
            incident_id,
            current.value,
            to_state.value,
            reason,
            utc_now_iso(),
            increment_retry=(to_state == IncidentState.FAILED),
            last_error=last_error,
        )
        updated = self.storage.get_incident(incident_id)
        assert updated is not None
        return updated

    def attach_event(self, incident_id: str, event: SecurityEvent, content_sha256: str) -> None:
        self.storage.save_event(
            event_id=event.event_id,
            content_sha256=content_sha256,
            exam_id=event.exam_id,
            category=event.category.value,
            provenance=event.provenance.value,
            received_at=event.received_at,
            event_dict=event.model_dump(mode="json"),
        )
        self.storage.link_event(incident_id, event.event_id)

    def attach_custody(self, custody: ChainOfCustodyRecord, incident_id: str) -> None:
        self.storage.save_custody_record(
            evidence_id=custody.evidence_id,
            incident_id=incident_id,
            original_sha256=custody.original_sha256,
            record_dict=asdict(custody),
        )
