"""Execution adapters, flood protection, timeout handling, and ActionExecutor."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from backend.leak_intelligence.brain.events import CallerContext, ProvenanceStatus
from backend.schemas.canonical import canonical_sha256

from .actions import (
    ActionTier,
    InvalidActionTransitionError,
    ResponseActionRecord,
    ResponseActionState,
    ResponseStore,
    utc_now_iso,
)
from .authorization import ApprovalToken, AuthorizationError, AuthorizationGateway


@dataclass(frozen=True)
class ExecutionResult:
    status: str  # "succeeded" | "blocked" | "not_configured" | "failed" | "uncertain"
    execution_mode: str  # "simulated" | "production" | "unexecuted"
    receipt_id: str | None
    detail: str


@runtime_checkable
class ActionExecutionAdapter(Protocol):
    """Injectable adapter for executing permitted low-risk or conditional actions."""

    def execute(self, action: ResponseActionRecord) -> ExecutionResult:
        ...

    def reconcile(self, action: ResponseActionRecord) -> ExecutionResult:
        ...


class FailClosedExecutionAdapter:
    """Default production adapter: fails closed when M1/M4 executors are not wired."""

    def execute(self, action: ResponseActionRecord) -> ExecutionResult:
        if action.action_tier == ActionTier.HIGH_IMPACT:
            return ExecutionResult(
                status="blocked",
                execution_mode="unexecuted",
                receipt_id=None,
                detail="High-impact actions cannot be executed by GhostResponse directly; requires M1/authority executor.",
            )
        return ExecutionResult(
            status="not_configured",
            execution_mode="unexecuted",
            receipt_id=None,
            detail=f"No production executor configured for {action.action_type}; failing closed.",
        )

    def reconcile(self, action: ResponseActionRecord) -> ExecutionResult:
        return ExecutionResult(
            status="not_configured",
            execution_mode="unexecuted",
            receipt_id=None,
            detail="No production executor configured to reconcile uncertain action.",
        )


class SimulatedExecutionAdapter:
    """Explicitly simulated executor for integration tests only."""

    def __init__(self, *, simulate_timeout_on: set[str] | None = None) -> None:
        self._timeout_types = simulate_timeout_on or set()
        self.executed_actions: list[str] = []

    def execute(self, action: ResponseActionRecord) -> ExecutionResult:
        if action.action_tier == ActionTier.HIGH_IMPACT:
            return ExecutionResult(
                status="blocked",
                execution_mode="unexecuted",
                receipt_id=None,
                detail="High-impact action blocked from automated execution even in simulation.",
            )
        if action.action_type in self._timeout_types:
            return ExecutionResult(
                status="uncertain",
                execution_mode="simulated",
                receipt_id=None,
                detail=f"Simulated timeout during {action.action_type}; outcome uncertain until reconciled.",
            )
        self.executed_actions.append(action.action_id)
        receipt = "SIM-RCPT-" + canonical_sha256({"action_id": action.action_id, "ts": utc_now_iso()})[:12]
        return ExecutionResult(
            status="succeeded",
            execution_mode="simulated",
            receipt_id=receipt,
            detail=f"Simulated execution succeeded for {action.action_type}.",
        )

    def reconcile(self, action: ResponseActionRecord) -> ExecutionResult:
        return ExecutionResult(
            status="succeeded",
            execution_mode="simulated",
            receipt_id=f"SIM-RECON-{action.action_id[:8]}",
            detail="Simulated reconciliation confirmed completion.",
        )


@dataclass(frozen=True)
class ExecutorConfig:
    max_notifications_per_incident: int = 3
    max_mask_requests_per_incident: int = 5


class ActionExecutor:
    """Executes authorized low-risk/conditional actions with flood and concurrency guards."""

    def __init__(
        self,
        store: ResponseStore,
        auth_gateway: AuthorizationGateway,
        adapter: ActionExecutionAdapter | None = None,
        config: ExecutorConfig | None = None,
    ) -> None:
        self.store = store
        self.auth = auth_gateway
        self.adapter = adapter or FailClosedExecutionAdapter()
        self.config = config or ExecutorConfig()
        self._exec_lock = store.execution_lock

    def execute_action(
        self,
        action_id: str,
        *,
        caller: CallerContext,
        approval: ApprovalToken | None = None,
        current_assessment_version: int | None = None,
        current_assignment_commitment: str | None = None,
    ) -> ResponseActionRecord:
        with self._exec_lock:
            return self._execute_action_locked(
                action_id,
                caller=caller,
                approval=approval,
                current_assessment_version=current_assessment_version,
                current_assignment_commitment=current_assignment_commitment,
            )

    def _execute_action_locked(
        self,
        action_id: str,
        *,
        caller: CallerContext,
        approval: ApprovalToken | None = None,
        current_assessment_version: int | None = None,
        current_assignment_commitment: str | None = None,
    ) -> ResponseActionRecord:
        rec = self.store.get_action(action_id)
        if rec is None:
            raise KeyError(f"Unknown action_id: {action_id}")
        self._require_authenticated_caller(caller)

        if rec.state == ResponseActionState.EXECUTING:
            if self.store.is_execution_active(action_id):
                return rec
            return self._reconcile_uncertain_execution(rec)
        if rec.state == ResponseActionState.SUCCEEDED:
            return rec  # Idempotent
        if rec.execution_uncertain:
            return self._reconcile_uncertain_execution(rec)

        if rec.attempts >= rec.max_retries:
            if rec.state != ResponseActionState.BLOCKED:
                return self.store.transition(
                    action_id,
                    ResponseActionState.BLOCKED,
                    reason="retry_exhausted",
                )
            return rec

        # Flood protection for notifications and masking
        if rec.action_type == "NOTIFY_SECURITY_AUTHORITY":
            sent = sum(
                1 for a in self.store.list_actions(incident_id=rec.incident_id, state=ResponseActionState.SUCCEEDED)
                if a.action_type == "NOTIFY_SECURITY_AUTHORITY"
            )
            if sent >= self.config.max_notifications_per_incident:
                if rec.state == ResponseActionState.PROPOSED:
                    self.store.transition(action_id, ResponseActionState.VALIDATING, reason="flood_check")
                return self.store.transition(
                    action_id,
                    ResponseActionState.BLOCKED,
                    reason="notification_flood_limit_reached",
                )
        if rec.action_type == "REQUEST_SECURE_VIEWER_MASK":
            masked = sum(
                1 for a in self.store.list_actions(incident_id=rec.incident_id, state=ResponseActionState.SUCCEEDED)
                if a.action_type == "REQUEST_SECURE_VIEWER_MASK"
            )
            if masked >= self.config.max_mask_requests_per_incident:
                if rec.state == ResponseActionState.PROPOSED:
                    self.store.transition(action_id, ResponseActionState.VALIDATING, reason="flood_check")
                return self.store.transition(
                    action_id,
                    ResponseActionState.BLOCKED,
                    reason="mask_request_flood_limit_reached",
                )

        if rec.state == ResponseActionState.PROPOSED:
            try:
                rec = self.store.transition(
                    action_id,
                    ResponseActionState.VALIDATING,
                    reason="validating_authorization",
                )
            except InvalidActionTransitionError:
                current = self.store.get_action(action_id)
                if current is None or current.state not in (
                    ResponseActionState.VALIDATING,
                    ResponseActionState.APPROVAL_REQUIRED,
                    ResponseActionState.APPROVED,
                    ResponseActionState.EXECUTING,
                    ResponseActionState.SUCCEEDED,
                ):
                    raise
                self._require_authenticated_caller(caller)
                return current

        # High-impact actions must never be directly executed by GhostResponse
        if rec.action_tier == ActionTier.HIGH_IMPACT:
            if rec.state == ResponseActionState.VALIDATING:
                return self.store.transition(
                    action_id,
                    ResponseActionState.APPROVAL_REQUIRED,
                    reason="high_impact_requires_external_authority_executor",
                )
            return rec

        ok, reason = self.auth.verify_action_authorization(
            rec,
            caller=caller,
            approval=approval,
            current_assessment_version=current_assessment_version,
            current_assignment_commitment=current_assignment_commitment,
        )
        if not ok:
            target_state = (
                ResponseActionState.EXPIRED
                if "expired" in reason.lower()
                else (
                    ResponseActionState.APPROVAL_REQUIRED
                    if "requires explicit bound approval" in reason
                    else ResponseActionState.REJECTED
                )
            )
            if rec.state == ResponseActionState.VALIDATING:
                return self.store.transition(action_id, target_state, reason=reason)
            return self.store.transition(action_id, target_state, reason=reason)

        if rec.state in (ResponseActionState.VALIDATING, ResponseActionState.APPROVAL_REQUIRED):
            try:
                rec = self.store.transition(action_id, ResponseActionState.APPROVED, reason=reason)
            except InvalidActionTransitionError:
                current = self.store.get_action(action_id)
                if current is None or current.state not in (
                    ResponseActionState.APPROVED,
                    ResponseActionState.EXECUTING,
                    ResponseActionState.SUCCEEDED,
                ):
                    raise
                self._require_authenticated_caller(caller)
                return current

        self.store.mark_execution_active(action_id)
        try:
            rec = self.store.transition(
                action_id,
                ResponseActionState.EXECUTING,
                reason="dispatching_to_adapter",
                increment_attempt=True,
            )
        except InvalidActionTransitionError:
            self.store.clear_execution_active(action_id)
            current = self.store.get_action(action_id)
            if current is None or current.state not in (
                ResponseActionState.EXECUTING,
                ResponseActionState.SUCCEEDED,
            ):
                raise
            self._require_authenticated_caller(caller)
            return current
        except Exception:
            self.store.clear_execution_active(action_id)
            raise

        try:
            try:
                res = self.adapter.execute(rec)
            except TimeoutError as exc:
                return self.store.transition(
                    action_id,
                    ResponseActionState.FAILED,
                    reason=f"timeout:{exc}",
                    execution_uncertain=True,
                )
            except Exception as exc:
                return self.store.transition(
                    action_id,
                    ResponseActionState.FAILED,
                    reason=f"adapter_error:{type(exc).__name__}",
                    execution_uncertain=True,
                )

            if res.status == "succeeded":
                return self.store.transition(
                    action_id,
                    ResponseActionState.SUCCEEDED,
                    reason=res.detail,
                    execution_mode=res.execution_mode,
                    execution_uncertain=False,
                    receipt={"receipt_id": res.receipt_id, "detail": res.detail, "mode": res.execution_mode},
                )
            if res.status == "uncertain":
                return self.store.transition(
                    action_id,
                    ResponseActionState.FAILED,
                    reason=res.detail,
                    execution_mode=res.execution_mode,
                    execution_uncertain=True,
                )
            if res.status in ("blocked", "not_configured"):
                return self.store.transition(
                    action_id,
                    ResponseActionState.BLOCKED,
                    reason=res.detail,
                    execution_mode=res.execution_mode,
                )
            return self.store.transition(
                action_id,
                ResponseActionState.FAILED,
                reason=res.detail,
                execution_mode=res.execution_mode,
                execution_uncertain=True,
            )
        finally:
            self.store.clear_execution_active(action_id)

    @staticmethod
    def _require_authenticated_caller(caller: CallerContext) -> None:
        if not caller.authenticated or caller.provenance == ProvenanceStatus.UNVERIFIED_EXTERNAL:
            raise AuthorizationError("Unauthenticated or external caller cannot inspect or reconcile an action.")

    def _reconcile_uncertain_execution(
        self, action: ResponseActionRecord
    ) -> ResponseActionRecord:
        res = self.adapter.reconcile(action)
        if res.status == "succeeded":
            return self.store.transition(
                action.action_id,
                ResponseActionState.SUCCEEDED,
                reason=f"reconciled:{res.detail}",
                execution_mode=res.execution_mode,
                execution_uncertain=False,
                receipt={"receipt_id": res.receipt_id, "detail": res.detail, "mode": res.execution_mode},
            )
        return action
