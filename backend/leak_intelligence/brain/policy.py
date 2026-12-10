"""Deterministic policy-based recommendation engine (no autonomous high-impact execution)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Sequence

from backend.schemas.canonical import canonical_sha256
from backend.schemas.models import LeakReport, LeakSourceClass

from .audit import AuditVerificationStatus
from .events import EventCategory, SecurityEvent
from .risk import RiskAssessment, SeverityLevel

DECISION_POLICY_VERSION = "decision-policy-v1.0.0"


class RecommendationActionType(str, Enum):
    PRESERVE_EVIDENCE = "PRESERVE_EVIDENCE"
    REQUEST_ADDITIONAL_EVIDENCE = "REQUEST_ADDITIONAL_EVIDENCE"
    RUN_FORENSIC_INVESTIGATION = "RUN_FORENSIC_INVESTIGATION"
    VERIFY_AUDIT_INTEGRITY = "VERIFY_AUDIT_INTEGRITY"
    CORRELATE_SECURITY_EVENTS = "CORRELATE_SECURITY_EVENTS"
    NOTIFY_SECURITY_AUTHORITY = "NOTIFY_SECURITY_AUTHORITY"
    REQUEST_SESSION_REVIEW = "REQUEST_SESSION_REVIEW"
    REQUEST_ACCESS_RESTRICTION = "REQUEST_ACCESS_RESTRICTION"
    REQUEST_SECURE_VIEWER_MASK = "REQUEST_SECURE_VIEWER_MASK"
    EVALUATE_ALTERNATIVE_PAPERS = "EVALUATE_ALTERNATIVE_PAPERS"
    ESCALATE_FOR_HUMAN_REVIEW = "ESCALATE_FOR_HUMAN_REVIEW"
    MONITOR_FOR_CORROBORATION = "MONITOR_FOR_CORROBORATION"
    DISMISS_WITH_DOCUMENTED_REASON = "DISMISS_WITH_DOCUMENTED_REASON"


class RecommendationStatus(str, Enum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    REJECTED = "rejected"


class ExecutionStatus(str, Enum):
    NOT_EXECUTED = "not_executed"
    CONFIRMED_BY_EXECUTOR = "confirmed_by_executor"


@dataclass(frozen=True)
class ActionRecommendation:
    action_id: str
    incident_id: str
    action_type: RecommendationActionType
    priority: int
    reason: str
    supporting_evidence_refs: tuple[str, ...]
    required_preconditions: tuple[str, ...]
    authorization_required: str
    idempotency_key: str
    policy_version: str = DECISION_POLICY_VERSION
    recommendation_status: RecommendationStatus = RecommendationStatus.PROPOSED
    execution_status: ExecutionStatus = ExecutionStatus.NOT_EXECUTED

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["action_type"] = self.action_type.value
        d["recommendation_status"] = self.recommendation_status.value
        d["execution_status"] = self.execution_status.value
        return d


class DecisionEngine:
    """Generates auditable next-action recommendations without executing high-impact changes."""

    def recommend(
        self,
        *,
        incident_id: str,
        events: Sequence[SecurityEvent],
        assessment: RiskAssessment,
        leak_report: LeakReport | None = None,
        audit_status: AuditVerificationStatus | None = None,
    ) -> list[ActionRecommendation]:
        recs: list[ActionRecommendation] = []
        ev_refs = tuple(sorted({e.event_id for e in events}))

        def add(
            action_type: RecommendationActionType,
            priority: int,
            reason: str,
            preconditions: tuple[str, ...],
            auth_req: str,
        ) -> None:
            idem = canonical_sha256({
                "incident_id": incident_id,
                "action_type": action_type.value,
                "policy": DECISION_POLICY_VERSION,
            })[:24]
            recs.append(
                ActionRecommendation(
                    action_id=f"ACT-{idem[:12]}",
                    incident_id=incident_id,
                    action_type=action_type,
                    priority=priority,
                    reason=reason,
                    supporting_evidence_refs=ev_refs,
                    required_preconditions=preconditions,
                    authorization_required=auth_req,
                    idempotency_key=idem,
                )
            )

        # Always preserve evidence when events exist
        if events:
            add(
                RecommendationActionType.PRESERVE_EVIDENCE,
                1,
                "Preserve original evidence hashes and chain-of-custody records.",
                ("evidence_ingested",),
                "automated_custody_only",
            )

        if assessment.audit_integrity_risk == "elevated_audit_invalid" or (
            audit_status and audit_status.chain_status != "chain_verified"
        ):
            add(
                RecommendationActionType.VERIFY_AUDIT_INTEGRITY,
                1,
                "Verify audit hash chain and independent checkpoints before relying on audit records.",
                ("audit_adapter_available",),
                "security_auditor",
            )

        if leak_report is not None and leak_report.source_class == LeakSourceClass.FABRICATED:
            add(
                RecommendationActionType.DISMISS_WITH_DOCUMENTED_REASON,
                4,
                "Submitted leak content matched no bank questions (fabricated).",
                ("human_verification_of_dismissal",),
                "incident_commander",
            )
            return recs

        if any(e.category in (EventCategory.CAMERA_CAPABLE_DEVICE_DETECTED, EventCategory.SCREEN_CAPTURE_ALERT) for e in events):
            add(
                RecommendationActionType.REQUEST_SECURE_VIEWER_MASK,
                2,
                "Local camera/screen alert reported; recommend local secure-viewer masking and session review.",
                ("centre_local_policy_check",),
                "centre_proctor_or_security_officer",
            )
            add(
                RecommendationActionType.REQUEST_SESSION_REVIEW,
                2,
                "Review local centre session logs; camera alert alone does not prove photography.",
                ("session_logs_available",),
                "security_officer",
            )

        if assessment.overall_severity in (SeverityLevel.CRITICAL, SeverityLevel.HIGH):
            add(
                RecommendationActionType.NOTIFY_SECURITY_AUTHORITY,
                1,
                f"Severity {assessment.overall_severity.value}: notify central security authority with redacted/authorized summary.",
                ("human_review_required",),
                "central_security_authority",
            )
            add(
                RecommendationActionType.EVALUATE_ALTERNATIVE_PAPERS,
                2,
                "Evaluate candidate alternative papers for potentially exposed centres (do not mutate assignments automatically).",
                ("central_authority_approval", "trustee_quorum_if_reissue"),
                "central_exam_controller_and_trustees",
            )
            add(
                RecommendationActionType.ESCALATE_FOR_HUMAN_REVIEW,
                1,
                "High-impact containment/recovery decisions require explicit human authorization.",
                ("authorized_reviewer_assigned",),
                "incident_commander",
            )
        elif assessment.overall_severity == SeverityLevel.MEDIUM:
            add(
                RecommendationActionType.CORRELATE_SECURITY_EVENTS,
                2,
                "Correlate additional centre/release telemetry to resolve attribution or timing uncertainty.",
                ("telemetry_available",),
                "security_analyst",
            )
            add(
                RecommendationActionType.REQUEST_ADDITIONAL_EVIDENCE,
                3,
                "Request corroborating evidence before escalating containment.",
                ("evidence_channel_open",),
                "security_analyst",
            )
        else:
            add(
                RecommendationActionType.MONITOR_FOR_CORROBORATION,
                4,
                "Insufficient or uncorroborated evidence; continue monitoring without disruptive action.",
                ("monitoring_active",),
                "automated_monitoring_only",
            )

        return recs
