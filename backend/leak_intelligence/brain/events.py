"""Validated internal security event model and AuditEvent adapters for GhostBrain."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from backend.schemas.common import CentreId, ExamId, PaperId, Sha256Hex, UtcTimestamp
from backend.schemas.models import AuditAction, AuditEvent

GHOSTBRAIN_CONFIG_VERSION = "ghostbrain-v1.0.0"


class EventCategory(str, Enum):
    SUSPECTED_LEAK_RECEIVED = "suspected_leak_received"
    PUBLIC_LEAK_REPORTED = "public_leak_reported"
    ANONYMOUS_TIP_RECEIVED = "anonymous_tip_received"
    CAMERA_CAPABLE_DEVICE_DETECTED = "camera_capable_device_detected"
    SCREEN_CAPTURE_ALERT = "screen_capture_alert"
    PRE_RELEASE_ACCESS_ATTEMPT = "pre_release_access_attempt"
    AUTHORIZATION_FAILURE = "authorization_failure"
    CROSS_CENTRE_ACCESS_ATTEMPT = "cross_centre_access_attempt"
    UNUSUAL_EXPORT_ACTIVITY = "unusual_export_activity"
    WATERMARK_EVIDENCE_RECEIVED = "watermark_evidence_received"
    AUDIT_INTEGRITY_FAILURE = "audit_integrity_failure"
    RELEASE_CONFIRMED = "release_confirmed"
    RELEASE_TOKEN_ISSUED = "release_token_issued"
    DECRYPTION_UNCONFIRMED = "decryption_unconfirmed"
    CANDIDATE_SESSION_STARTED = "candidate_session_started"
    FORENSIC_ANALYSIS_COMPLETED = "forensic_analysis_completed"


class ProvenanceStatus(str, Enum):
    VERIFIED_INTERNAL = "verified_internal"
    UNVERIFIED_EXTERNAL = "unverified_external"
    SIMULATED = "simulated"


class CallerContext(BaseModel):
    """Authenticated caller context; sole authority for event provenance."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    caller_id: str = Field(min_length=1, max_length=64)
    provenance: ProvenanceStatus
    authenticated: bool
    allowed_categories: frozenset[EventCategory]


class SecurityEvent(BaseModel):
    """Validated internal GhostBrain security event."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: str = Field(min_length=1, max_length=64)
    exam_id: ExamId
    category: EventCategory
    source_component: str = Field(min_length=1, max_length=64)
    source_event_id: str = Field(min_length=1, max_length=64)
    actor_ref: str | None = Field(default=None, max_length=64)
    centre_id: CentreId | None = None
    paper_id: PaperId | None = None
    session_id: str | None = Field(default=None, max_length=64)
    device_ref: str | None = Field(default=None, max_length=64)
    observed_at: UtcTimestamp | None = None
    received_at: UtcTimestamp
    evidence_sha256: Sha256Hex | None = None
    provenance: ProvenanceStatus
    payload: dict[str, Any] = Field(default_factory=dict)
    config_version: str = GHOSTBRAIN_CONFIG_VERSION


_AUDIT_ACTION_MAP: dict[AuditAction, EventCategory] = {
    AuditAction.RELEASE_ONLINE: EventCategory.RELEASE_TOKEN_ISSUED,
    AuditAction.RELEASE_OFFLINE_TOKEN_ISSUED: EventCategory.RELEASE_TOKEN_ISSUED,
    AuditAction.PACKAGE_DECRYPTED: EventCategory.DECRYPTION_UNCONFIRMED,
    AuditAction.DECRYPT_REJECTED: EventCategory.AUTHORIZATION_FAILURE,
    AuditAction.AUTH_REJECTED: EventCategory.AUTHORIZATION_FAILURE,
    AuditAction.INVALID_TOKEN: EventCategory.AUTHORIZATION_FAILURE,
    AuditAction.INTEGRITY_FAILURE: EventCategory.AUDIT_INTEGRITY_FAILURE,
    AuditAction.CANDIDATE_SESSION: EventCategory.CANDIDATE_SESSION_STARTED,
    AuditAction.LEAK_INVESTIGATED: EventCategory.FORENSIC_ANALYSIS_COMPLETED,
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def from_audit_event(
    audit: AuditEvent,
    *,
    provenance: ProvenanceStatus = ProvenanceStatus.VERIFIED_INTERNAL,
    centre_id: str | None = None,
    paper_id: str | None = None,
) -> SecurityEvent:
    """Adapt a shared AuditEvent into an internal SecurityEvent."""
    cat = _AUDIT_ACTION_MAP.get(audit.action, EventCategory.FORENSIC_ANALYSIS_COMPLETED)
    return SecurityEvent(
        event_id=f"AUD-{audit.event_id}"[:64],
        exam_id=audit.exam_id,
        category=cat,
        source_component=f"audit:{audit.actor_type}",
        source_event_id=audit.event_id,
        actor_ref=audit.actor_id,
        centre_id=centre_id,
        paper_id=paper_id,
        observed_at=audit.timestamp,
        received_at=utc_now_iso(),
        evidence_sha256=audit.payload_sha256,
        provenance=provenance,
        payload={
            "audit_action": audit.action.value,
            "audit_sequence": audit.sequence,
            "subject_ids": list(audit.subject_ids),
            "event_sha256": audit.event_sha256,
        },
    )
