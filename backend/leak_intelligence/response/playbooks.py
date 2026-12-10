"""Deterministic response playbooks and action tier classification."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from backend.leak_intelligence.brain.events import EventCategory, SecurityEvent
from backend.leak_intelligence.brain.policy import ActionRecommendation, RecommendationActionType
from backend.leak_intelligence.brain.risk import RiskAssessment
from backend.schemas.canonical import canonical_sha256

from .actions import (
    RESPONSE_POLICY_VERSION,
    ActionTier,
    ResponseActionRecord,
    ResponseActionState,
    utc_expiry_iso,
    utc_now_iso,
)

ACTION_TIER_MAP: dict[str, ActionTier] = {
    # A. Low-risk autonomous
    RecommendationActionType.PRESERVE_EVIDENCE.value: ActionTier.LOW_RISK_AUTONOMOUS,
    RecommendationActionType.RUN_FORENSIC_INVESTIGATION.value: ActionTier.LOW_RISK_AUTONOMOUS,
    RecommendationActionType.VERIFY_AUDIT_INTEGRITY.value: ActionTier.LOW_RISK_AUTONOMOUS,
    RecommendationActionType.CORRELATE_SECURITY_EVENTS.value: ActionTier.LOW_RISK_AUTONOMOUS,
    RecommendationActionType.REQUEST_ADDITIONAL_EVIDENCE.value: ActionTier.LOW_RISK_AUTONOMOUS,
    RecommendationActionType.MONITOR_FOR_CORROBORATION.value: ActionTier.LOW_RISK_AUTONOMOUS,
    RecommendationActionType.DISMISS_WITH_DOCUMENTED_REASON.value: ActionTier.LOW_RISK_AUTONOMOUS,
    "RECORD_INCIDENT_ASSESSMENT": ActionTier.LOW_RISK_AUTONOMOUS,
    "GENERATE_RESTRICTED_REPORT": ActionTier.LOW_RISK_AUTONOMOUS,
    # B. Conditional security actions
    RecommendationActionType.REQUEST_SECURE_VIEWER_MASK.value: ActionTier.CONDITIONAL_SECURITY,
    RecommendationActionType.REQUEST_SESSION_REVIEW.value: ActionTier.CONDITIONAL_SECURITY,
    RecommendationActionType.REQUEST_ACCESS_RESTRICTION.value: ActionTier.CONDITIONAL_SECURITY,
    RecommendationActionType.NOTIFY_SECURITY_AUTHORITY.value: ActionTier.CONDITIONAL_SECURITY,
    # C. High-impact actions (require explicit external authorization)
    RecommendationActionType.EVALUATE_ALTERNATIVE_PAPERS.value: ActionTier.HIGH_IMPACT,
    RecommendationActionType.ESCALATE_FOR_HUMAN_REVIEW.value: ActionTier.HIGH_IMPACT,
    "REPLACE_ASSIGNED_PAPER": ActionTier.HIGH_IMPACT,
    "REVOKE_ACCESS": ActionTier.HIGH_IMPACT,
    "REISSUE_ENCRYPTED_PACKAGES": ActionTier.HIGH_IMPACT,
    "INVALIDATE_RELEASE_CREDENTIALS": ActionTier.HIGH_IMPACT,
    "DELAY_OR_CANCEL_EXAM": ActionTier.HIGH_IMPACT,
}


def classify_action_tier(action_type: str) -> ActionTier:
    return ACTION_TIER_MAP.get(action_type, ActionTier.HIGH_IMPACT)


@dataclass(frozen=True)
class PlaybookPlan:
    playbook_name: str
    notes: tuple[str, ...]
    actions: tuple[ResponseActionRecord, ...]


def build_playbook_actions(
    *,
    incident_id: str,
    exam_id: str,
    assessment_version: int,
    assessment: RiskAssessment,
    events: Sequence[SecurityEvent],
    recommendations: Sequence[ActionRecommendation],
    initiator_id: str = "ghostresponse",
) -> PlaybookPlan:
    """Convert GhostBrain recommendations + events into deterministic ResponseActionRecords."""
    categories = {e.category for e in events}
    notes: list[str] = []

    if EventCategory.CAMERA_CAPABLE_DEVICE_DETECTED in categories:
        playbook = "camera_capable_device_detection"
        notes.append("Camera presence does not prove photography or paper disclosure.")
    elif EventCategory.PRE_RELEASE_ACCESS_ATTEMPT in categories:
        playbook = "unauthorized_access_before_release"
        notes.append("Continue denying pre-release access; do not modify M1 cryptographic release controls.")
    elif EventCategory.AUDIT_INTEGRITY_FAILURE in categories or assessment.audit_integrity_risk == "elevated_audit_invalid":
        playbook = "audit_integrity_failure"
        notes.append("Affected audit records marked untrusted; untrusted records cannot authorize high-impact actions.")
    elif assessment.content_authenticity == "likely_fabricated":
        playbook = "fabricated_or_insufficient_evidence_leak"
        notes.append("Avoid disruptive actions; dismiss only with documented reason.")
    elif EventCategory.SUSPECTED_LEAK_RECEIVED in categories:
        playbook = "suspected_leaked_examination_paper"
    else:
        playbook = "general_security_triage"

    notes.append("Automated playbooks never declare individual guilt or execute high-impact examination changes.")

    centre_targets = tuple(sorted({e.centre_id for e in events if e.centre_id}))
    now = utc_now_iso()
    exp = utc_expiry_iso(24)
    actions: list[ResponseActionRecord] = []

    for rec in recommendations:
        tier = classify_action_tier(rec.action_type.value)
        idem = canonical_sha256({
            "incident_id": incident_id,
            "exam_id": exam_id,
            "action_type": rec.action_type.value,
            "assessment_version": assessment_version,
            "policy": RESPONSE_POLICY_VERSION,
        })[:24]
        actions.append(
            ResponseActionRecord(
                action_id=f"RSP-{idem[:12]}",
                incident_id=incident_id,
                exam_id=exam_id,
                action_type=rec.action_type.value,
                action_tier=tier,
                target_refs=centre_targets,
                policy_version=RESPONSE_POLICY_VERSION,
                assessment_version=assessment_version,
                supporting_evidence_refs=rec.supporting_evidence_refs,
                authorization_required=rec.authorization_required,
                preconditions=rec.required_preconditions,
                idempotency_key=idem,
                created_at=now,
                expires_at=exp,
                state=ResponseActionState.PROPOSED,
                initiator_id=initiator_id,
            )
        )

    return PlaybookPlan(playbook_name=playbook, notes=tuple(notes), actions=tuple(actions))
