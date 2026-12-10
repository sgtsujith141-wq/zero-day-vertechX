"""Authorization gateway and bound approval verification for GhostResponse."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from backend.leak_intelligence.brain.events import CallerContext, ProvenanceStatus
from backend.schemas.common import ExamId, UtcTimestamp

from .actions import ActionTier, ResponseActionRecord, ResponseStore


class AuthorizationError(PermissionError):
    """Raised when an approval or caller fails security verification."""


class ApprovalToken(BaseModel):
    """Bound approval payload verified via an injectable ApprovalVerifier."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    approval_id: str = Field(min_length=1, max_length=64)
    incident_id: str = Field(min_length=1, max_length=64)
    exam_id: ExamId
    action_id: str = Field(min_length=1, max_length=64)
    action_type: str = Field(min_length=1, max_length=64)
    target_refs: tuple[str, ...] = ()
    assessment_version: int = Field(ge=0)
    policy_version: str = Field(min_length=1, max_length=64)
    assignment_commitment: str | None = None
    approver_id: str = Field(min_length=1, max_length=64)
    approver_role: str = Field(min_length=1, max_length=64)
    issued_at: UtcTimestamp
    expires_at: UtcTimestamp
    proof_token: str = Field(min_length=1, max_length=256)


@runtime_checkable
class ApprovalVerifier(Protocol):
    """Injectable verifier for M1's cryptographic/trustee approval infrastructure."""

    def verify(self, approval: ApprovalToken) -> tuple[bool, str]:
        ...


class FailClosedApprovalVerifier:
    """Default verifier when M1's approval infrastructure is unavailable."""

    def verify(self, approval: ApprovalToken) -> tuple[bool, str]:
        return False, "No trusted approval verifier configured; failing closed."


class SimulatedApprovalVerifier:
    """Explicitly simulated verifier for standalone tests only."""

    def __init__(self, *, valid_proof_prefix: str = "SIM-APPROVED:") -> None:
        self._prefix = valid_proof_prefix

    def verify(self, approval: ApprovalToken) -> tuple[bool, str]:
        if not approval.proof_token.startswith(self._prefix):
            return False, "Invalid simulated approval proof."
        return True, "simulated_proof_verified"


def _parse_utc(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


class AuthorizationGateway:
    """Enforces caller authentication, bound approvals, expiry, and separation of duties."""

    def __init__(
        self,
        store: ResponseStore,
        verifier: ApprovalVerifier | None = None,
    ) -> None:
        self.store = store
        self.verifier = verifier or FailClosedApprovalVerifier()

    def verify_action_authorization(
        self,
        action: ResponseActionRecord,
        *,
        caller: CallerContext,
        approval: ApprovalToken | None = None,
        current_assessment_version: int | None = None,
        current_assignment_commitment: str | None = None,
        now_utc: datetime | None = None,
    ) -> tuple[bool, str]:
        now = now_utc or datetime.now(timezone.utc)

        if not caller.authenticated or caller.provenance == ProvenanceStatus.UNVERIFIED_EXTERNAL:
            return False, "Unauthenticated or external caller cannot authorize response actions."

        if _parse_utc(action.expires_at) <= now:
            return False, "Action has expired."

        if current_assessment_version is not None and action.assessment_version != current_assessment_version:
            return False, (
                f"Stale assessment version: action bound to v{action.assessment_version}, "
                f"current is v{current_assessment_version}."
            )

        if (
            current_assignment_commitment is not None
            and action.assignment_commitment is not None
            and action.assignment_commitment != current_assignment_commitment
        ):
            return False, "Stale assignment commitment: assignment changed after action was proposed."

        # Low-risk autonomous actions are permitted for authenticated internal/simulated callers
        if action.action_tier == ActionTier.LOW_RISK_AUTONOMOUS:
            return True, "low_risk_autonomous_permitted"

        # Conditional & high-impact actions require a bound ApprovalToken verified by ApprovalVerifier
        if approval is None:
            return False, f"Action tier {action.action_tier.value} requires explicit bound approval."

        ok, msg = self.verifier.verify(approval)
        if not ok:
            return False, msg

        if approval.approver_role != action.authorization_required:
            return False, "Approval approver_role does not satisfy the action's authorization_required role."
        if approval.incident_id != action.incident_id or approval.exam_id != action.exam_id:
            return False, "Approval bound to wrong incident or exam."
        if approval.action_id != action.action_id or approval.action_type != action.action_type:
            return False, "Approval bound to wrong action_id or action_type."
        if tuple(approval.target_refs) != tuple(action.target_refs):
            return False, "Approval target_refs mismatch."
        if approval.assessment_version != action.assessment_version:
            return False, "Approval bound to wrong assessment_version."
        if approval.policy_version != action.policy_version:
            return False, "Approval bound to wrong policy_version."
        if (
            action.assignment_commitment is not None
            and approval.assignment_commitment != action.assignment_commitment
        ):
            return False, "Approval assignment_commitment mismatch."
        if _parse_utc(approval.expires_at) <= now:
            return False, "Approval token has expired."

        # Separation of duties for high-impact actions
        if action.action_tier == ActionTier.HIGH_IMPACT and approval.approver_id == action.initiator_id:
            return False, "Separation of duties violation: initiator cannot self-approve high-impact action."

        # Replay protection
        if not self.store.mark_approval_used(approval.approval_id, action.action_id):
            return False, f"Approval {approval.approval_id} has already been used (replay rejected)."

        return True, "bound_approval_verified"
