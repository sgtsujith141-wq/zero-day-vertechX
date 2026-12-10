"""Tests for GhostResponse action lifecycle, authorization gateway, and execution safety."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
import threading
import time

import pytest

from backend.forensics.response_auth import (
    Ed25519ApprovalVerifier,
    RegisteredApprover,
    sign_approval,
)
from backend.leak_intelligence.brain.events import CallerContext, EventCategory, ProvenanceStatus
from backend.leak_intelligence.brain.orchestrator import make_ghostbrain
from backend.leak_intelligence.response import (
    ApprovalToken,
    FailClosedApprovalVerifier,
    FailClosedExecutionAdapter,
    ResponseActionState,
    SimulatedApprovalVerifier,
    SimulatedExecutionAdapter,
    make_ghostresponse,
)
from backend.leak_intelligence.response.actions import (
    RESPONSE_POLICY_VERSION,
    ActionTier,
    InvalidActionTransitionError,
    ResponseActionRecord,
    ResponseStore,
    utc_expiry_iso,
    utc_now_iso,
)
from backend.leak_intelligence.response.execution import ExecutionResult, ExecutorConfig
from backend.leak_intelligence.response.playbooks import classify_action_tier
from backend.security.primitives import ed25519_generate


def _internal_caller() -> CallerContext:
    return CallerContext(
        caller_id="sec-ops-1",
        provenance=ProvenanceStatus.VERIFIED_INTERNAL,
        authenticated=True,
        allowed_categories=frozenset(EventCategory),
    )


def _external_caller() -> CallerContext:
    return CallerContext(
        caller_id="anon",
        provenance=ProvenanceStatus.UNVERIFIED_EXTERNAL,
        authenticated=False,
        allowed_categories=frozenset({EventCategory.ANONYMOUS_TIP_RECEIVED}),
    )


def _make_action(
    store: ResponseStore,
    *,
    action_id: str = "RSP-1",
    action_type: str = "NOTIFY_SECURITY_AUTHORITY",
    tier: ActionTier = ActionTier.CONDITIONAL_SECURITY,
    exam_id: str = "EX-DEMO2026",
    expires_at: str | None = None,
    assignment_commitment: str | None = "comm-1",
) -> ResponseActionRecord:
    rec = ResponseActionRecord(
        action_id=action_id,
        incident_id="INC-1",
        exam_id=exam_id,
        action_type=action_type,
        action_tier=tier,
        target_refs=("C001",),
        policy_version=RESPONSE_POLICY_VERSION,
        assessment_version=1,
        supporting_evidence_refs=("EV-1",),
        authorization_required="security_authority",
        preconditions=("human_review",),
        idempotency_key=f"idem-{action_id}",
        created_at=utc_now_iso(),
        expires_at=expires_at or utc_expiry_iso(24),
        initiator_id="initiator-A",
        assignment_commitment=assignment_commitment,
    )
    store.create_action(rec)
    return rec


def test_invalid_action_transition_rejected(tmp_path: Path) -> None:
    gb = make_ghostbrain(db_path=tmp_path / "t1.db", synthetic_mode=True)
    resp = make_ghostresponse(gb)
    _make_action(resp.store, action_id="RSP-TRANS")
    with pytest.raises(InvalidActionTransitionError):
        resp.store.transition("RSP-TRANS", ResponseActionState.SUCCEEDED, reason="skip")
    gb.storage.close()


def test_authorization_rejects_forged_expired_wrong_action_cross_exam_and_stale(tmp_path: Path) -> None:
    gb = make_ghostbrain(db_path=tmp_path / "t2.db", synthetic_mode=True)
    # Default FailClosedApprovalVerifier rejects even well-formed tokens
    resp_closed = make_ghostresponse(gb)
    _make_action(resp_closed.store, action_id="RSP-CLOSED")
    tok = ApprovalToken(
        approval_id="APP-1",
        incident_id="INC-1",
        exam_id="EX-DEMO2026",
        action_id="RSP-CLOSED",
        action_type="NOTIFY_SECURITY_AUTHORITY",
        target_refs=("C001",),
        assessment_version=1,
        policy_version=RESPONSE_POLICY_VERSION,
        assignment_commitment="comm-1",
        approver_id="approver-B",
        approver_role="security_authority",
        issued_at=utc_now_iso(),
        expires_at=utc_expiry_iso(1),
        proof_token="SIM-APPROVED:ok",
    )
    res_closed = resp_closed.executor.execute_action("RSP-CLOSED", caller=_internal_caller(), approval=tok)
    assert res_closed.state == ResponseActionState.REJECTED

    # With SimulatedApprovalVerifier, test forged, wrong action, expired, stale assessment/commitment
    resp = make_ghostresponse(
        gb,
        approval_verifier=SimulatedApprovalVerifier(),
        execution_adapter=SimulatedExecutionAdapter(),
    )
    _make_action(resp.store, action_id="RSP-A1")

    forged_tok = tok.model_copy(update={"action_id": "RSP-A1", "proof_token": "FORGED"})
    assert resp.executor.execute_action("RSP-A1", caller=_internal_caller(), approval=forged_tok).state == ResponseActionState.REJECTED

    _make_action(resp.store, action_id="RSP-A2")
    wrong_action_tok = tok.model_copy(update={"action_id": "RSP-WRONG"})
    assert resp.executor.execute_action("RSP-A2", caller=_internal_caller(), approval=wrong_action_tok).state == ResponseActionState.REJECTED

    _make_action(resp.store, action_id="RSP-A3")
    cross_exam_tok = tok.model_copy(update={"action_id": "RSP-A3", "exam_id": "EX-OTHER99"})
    assert resp.executor.execute_action("RSP-A3", caller=_internal_caller(), approval=cross_exam_tok).state == ResponseActionState.REJECTED

    _make_action(resp.store, action_id="RSP-A4")
    expired_tok = tok.model_copy(update={"action_id": "RSP-A4", "expires_at": "2020-01-01T00:00:00Z"})
    assert resp.executor.execute_action("RSP-A4", caller=_internal_caller(), approval=expired_tok).state == ResponseActionState.EXPIRED

    _make_action(resp.store, action_id="RSP-A5")
    valid_a5 = tok.model_copy(update={"action_id": "RSP-A5", "approval_id": "APP-A5"})
    stale_assess = resp.executor.execute_action(
        "RSP-A5", caller=_internal_caller(), approval=valid_a5, current_assessment_version=2
    )
    assert stale_assess.state == ResponseActionState.REJECTED

    _make_action(resp.store, action_id="RSP-A6")
    valid_a6 = tok.model_copy(update={"action_id": "RSP-A6", "approval_id": "APP-A6"})
    stale_comm = resp.executor.execute_action(
        "RSP-A6", caller=_internal_caller(), approval=valid_a6, current_assignment_commitment="comm-NEW"
    )
    assert stale_comm.state == ResponseActionState.REJECTED

    _make_action(resp.store, action_id="RSP-A8")
    wrong_role = tok.model_copy(update={"action_id": "RSP-A8", "approval_id": "APP-A8", "approver_role": "sec"})
    assert resp.executor.execute_action("RSP-A8", caller=_internal_caller(), approval=wrong_role).state == ResponseActionState.REJECTED

    _make_action(resp.store, action_id="RSP-A9")
    wrong_target = tok.model_copy(update={"action_id": "RSP-A9", "approval_id": "APP-A9", "target_refs": ("C002",)})
    assert resp.executor.execute_action("RSP-A9", caller=_internal_caller(), approval=wrong_target).state == ResponseActionState.REJECTED

    _make_action(resp.store, action_id="RSP-A10")
    wrong_policy = tok.model_copy(update={"action_id": "RSP-A10", "approval_id": "APP-A10", "policy_version": "response-policy-v0"})
    assert resp.executor.execute_action("RSP-A10", caller=_internal_caller(), approval=wrong_policy).state == ResponseActionState.REJECTED

    _make_action(resp.store, action_id="RSP-A11")
    wrong_type = tok.model_copy(
        update={"action_id": "RSP-A11", "approval_id": "APP-A11", "action_type": "REQUEST_SECURE_VIEWER_MASK"}
    )
    assert resp.executor.execute_action("RSP-A11", caller=_internal_caller(), approval=wrong_type).state == ResponseActionState.REJECTED

    _make_action(resp.store, action_id="RSP-A12")
    wrong_incident = tok.model_copy(
        update={"action_id": "RSP-A12", "approval_id": "APP-A12", "incident_id": "INC-OTHER"}
    )
    assert resp.executor.execute_action("RSP-A12", caller=_internal_caller(), approval=wrong_incident).state == ResponseActionState.REJECTED

    _make_action(resp.store, action_id="RSP-A13")
    wrong_version = tok.model_copy(
        update={"action_id": "RSP-A13", "approval_id": "APP-A13", "assessment_version": 2}
    )
    assert resp.executor.execute_action("RSP-A13", caller=_internal_caller(), approval=wrong_version).state == ResponseActionState.REJECTED

    _make_action(resp.store, action_id="RSP-A14")
    wrong_commitment = tok.model_copy(
        update={
            "action_id": "RSP-A14",
            "approval_id": "APP-A14",
            "assignment_commitment": "comm-OTHER",
        }
    )
    assert resp.executor.execute_action("RSP-A14", caller=_internal_caller(), approval=wrong_commitment).state == ResponseActionState.REJECTED

    # External caller rejected
    _make_action(resp.store, action_id="RSP-A7", tier=ActionTier.LOW_RISK_AUTONOMOUS, action_type="PRESERVE_EVIDENCE")
    with pytest.raises(PermissionError, match="cannot inspect or reconcile"):
        resp.executor.execute_action("RSP-A7", caller=_external_caller())
    assert resp.store.get_action("RSP-A7").state == ResponseActionState.PROPOSED
    gb.storage.close()


def test_missing_executor_fails_closed_and_timeout_reconciles(tmp_path: Path) -> None:
    gb = make_ghostbrain(db_path=tmp_path / "t3.db", synthetic_mode=True)
    # Default FailClosedExecutionAdapter
    resp_fail = make_ghostresponse(gb, approval_verifier=SimulatedApprovalVerifier())
    _make_action(resp_fail.store, action_id="RSP-NOEXEC", tier=ActionTier.LOW_RISK_AUTONOMOUS, action_type="PRESERVE_EVIDENCE")
    res = resp_fail.executor.execute_action("RSP-NOEXEC", caller=_internal_caller())
    assert res.state == ResponseActionState.BLOCKED
    assert res.execution_mode == "unexecuted"

    # Timeout -> uncertain -> reconcile
    sim = SimulatedExecutionAdapter(simulate_timeout_on={"PRESERVE_EVIDENCE"})
    resp_to = make_ghostresponse(gb, approval_verifier=SimulatedApprovalVerifier(), execution_adapter=sim)
    _make_action(resp_to.store, action_id="RSP-TO", tier=ActionTier.LOW_RISK_AUTONOMOUS, action_type="PRESERVE_EVIDENCE")
    r_uncertain = resp_to.executor.execute_action("RSP-TO", caller=_internal_caller())
    assert r_uncertain.state == ResponseActionState.FAILED
    assert r_uncertain.execution_uncertain is True

    r_reconciled = resp_to.executor.execute_action("RSP-TO", caller=_internal_caller())
    assert r_reconciled.state == ResponseActionState.SUCCEEDED
    assert r_reconciled.execution_uncertain is False
    assert r_reconciled.execution_mode == "simulated"
    with pytest.raises(PermissionError, match="cannot inspect or reconcile"):
        resp_to.executor.execute_action("RSP-TO", caller=_external_caller())

    class _UnknownOutcomeAdapter:
        def __init__(self) -> None:
            self.execute_calls = 0
            self.reconcile_calls = 0

        def execute(self, action):
            self.execute_calls += 1
            raise RuntimeError("connection lost after dispatch")

        def reconcile(self, action):
            self.reconcile_calls += 1
            return ExecutionResult(
                status="uncertain",
                execution_mode="production",
                receipt_id=None,
                detail="External outcome remains unknown.",
            )

    uncertain_adapter = _UnknownOutcomeAdapter()
    resp_unknown = make_ghostresponse(
        gb,
        approval_verifier=SimulatedApprovalVerifier(),
        execution_adapter=uncertain_adapter,
    )
    _make_action(
        resp_unknown.store,
        action_id="RSP-UNKNOWN",
        tier=ActionTier.LOW_RISK_AUTONOMOUS,
        action_type="PRESERVE_EVIDENCE",
    )
    first = resp_unknown.executor.execute_action("RSP-UNKNOWN", caller=_internal_caller())
    second = resp_unknown.executor.execute_action("RSP-UNKNOWN", caller=_internal_caller())
    with pytest.raises(PermissionError, match="cannot inspect or reconcile"):
        resp_unknown.executor.execute_action("RSP-UNKNOWN", caller=_external_caller())
    assert first.state == ResponseActionState.FAILED
    assert first.execution_uncertain is True
    assert second.execution_uncertain is True
    assert uncertain_adapter.execute_calls == 1
    assert uncertain_adapter.reconcile_calls == 1
    gb.storage.close()


def test_persisted_executing_action_is_reconciled_after_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "restart-reconcile.db"
    first_brain = make_ghostbrain(db_path=db_path, synthetic_mode=True)
    first_response = make_ghostresponse(first_brain)
    action = _make_action(
        first_response.store,
        action_id="RSP-RESTART-UNCERTAIN",
        action_type="PRESERVE_EVIDENCE",
        tier=ActionTier.LOW_RISK_AUTONOMOUS,
    )
    first_response.store.transition(
        action.action_id, ResponseActionState.VALIDATING, reason="test"
    )
    first_response.store.transition(
        action.action_id, ResponseActionState.APPROVED, reason="test"
    )
    first_response.store.transition(
        action.action_id,
        ResponseActionState.EXECUTING,
        reason="test_crash_after_dispatch",
        increment_attempt=True,
    )
    first_brain.storage.close()

    class _ReconcileAfterRestart:
        def execute(self, action):
            raise AssertionError("an uncertain dispatch must not be executed again")

        def reconcile(self, action):
            return ExecutionResult(
                status="succeeded",
                execution_mode="production",
                receipt_id="RCPT-RECONCILED",
                detail="External side effect confirmed.",
            )

    restarted_brain = make_ghostbrain(db_path=db_path, synthetic_mode=True)
    restarted_response = make_ghostresponse(
        restarted_brain, execution_adapter=_ReconcileAfterRestart()
    )
    result = restarted_response.executor.execute_action(
        action.action_id, caller=_internal_caller()
    )

    assert result.state == ResponseActionState.SUCCEEDED
    assert result.receipt["receipt_id"] == "RCPT-RECONCILED"
    assert result.execution_uncertain is False
    restarted_brain.storage.close()


def test_unknown_executor_status_is_reconciled_before_any_retry(tmp_path: Path) -> None:
    gb = make_ghostbrain(db_path=tmp_path / "unknown-status.db", synthetic_mode=True)

    class _InvalidStatusAdapter:
        def __init__(self) -> None:
            self.execute_calls = 0
            self.reconcile_calls = 0

        def execute(self, action):
            self.execute_calls += 1
            return ExecutionResult(
                status="unexpected",
                execution_mode="production",
                receipt_id=None,
                detail="Adapter returned an unsupported status.",
            )

        def reconcile(self, action):
            self.reconcile_calls += 1
            return ExecutionResult(
                status="uncertain",
                execution_mode="production",
                receipt_id=None,
                detail="Outcome remains unknown.",
            )

    adapter = _InvalidStatusAdapter()
    response = make_ghostresponse(
        gb,
        approval_verifier=SimulatedApprovalVerifier(),
        execution_adapter=adapter,
    )
    action = _make_action(
        response.store,
        action_id="RSP-UNKNOWN-STATUS",
        action_type="PRESERVE_EVIDENCE",
        tier=ActionTier.LOW_RISK_AUTONOMOUS,
    )

    first = response.executor.execute_action(action.action_id, caller=_internal_caller())
    second = response.executor.execute_action(action.action_id, caller=_internal_caller())

    assert first.execution_uncertain is True
    assert second.execution_uncertain is True
    assert adapter.execute_calls == 1
    assert adapter.reconcile_calls == 1
    gb.storage.close()


def test_notification_flood_protection_and_concurrent_idempotency(tmp_path: Path) -> None:
    gb = make_ghostbrain(db_path=tmp_path / "t4.db", synthetic_mode=True)
    sim = SimulatedExecutionAdapter()
    resp = make_ghostresponse(
        gb,
        approval_verifier=SimulatedApprovalVerifier(),
        execution_adapter=sim,
        executor_config=ExecutorConfig(max_notifications_per_incident=1),
    )
    _make_action(resp.store, action_id="RSP-N1")
    _make_action(resp.store, action_id="RSP-N2")
    t1 = ApprovalToken(
        approval_id="APP-N1", incident_id="INC-1", exam_id="EX-DEMO2026", action_id="RSP-N1",
        action_type="NOTIFY_SECURITY_AUTHORITY", target_refs=("C001",), assessment_version=1,
        policy_version=RESPONSE_POLICY_VERSION, assignment_commitment="comm-1",
        approver_id="app-1", approver_role="security_authority", issued_at=utc_now_iso(), expires_at=utc_expiry_iso(1),
        proof_token="SIM-APPROVED:1",
    )
    t2 = t1.model_copy(update={"approval_id": "APP-N2", "action_id": "RSP-N2"})

    # Concurrent execution of RSP-N1 executes once
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda _: resp.executor.execute_action("RSP-N1", caller=_internal_caller(), approval=t1), range(3)))
    assert all(r.state == ResponseActionState.SUCCEEDED for r in results)
    assert sim.executed_actions.count("RSP-N1") == 1

    # Second notification blocked by flood limit
    r2 = resp.executor.execute_action("RSP-N2", caller=_internal_caller(), approval=t2)
    assert r2.state == ResponseActionState.BLOCKED
    gb.storage.close()


def test_concurrent_executors_dispatch_duplicate_action_once(tmp_path: Path) -> None:
    gb = make_ghostbrain(db_path=tmp_path / "multi-executor.db", synthetic_mode=True)

    class _CountingAdapter:
        def __init__(self) -> None:
            self.execute_calls = 0
            self._lock = threading.Lock()

        def execute(self, action):
            with self._lock:
                self.execute_calls += 1
            time.sleep(0.05)
            return ExecutionResult(
                status="succeeded",
                execution_mode="simulated",
                receipt_id="SIM-RCPT-ONCE",
                detail="Executed once.",
            )

        def reconcile(self, action):
            return ExecutionResult(
                status="uncertain",
                execution_mode="simulated",
                receipt_id=None,
                detail="No uncertain execution expected.",
            )

    adapter = _CountingAdapter()
    first = make_ghostresponse(gb, execution_adapter=adapter)
    second = make_ghostresponse(gb, execution_adapter=adapter)
    action = _make_action(
        first.store,
        action_id="RSP-MULTI-EXEC",
        action_type="PRESERVE_EVIDENCE",
        tier=ActionTier.LOW_RISK_AUTONOMOUS,
    )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda service: service.executor.execute_action(
                    action.action_id, caller=_internal_caller()
                ),
                (first, second),
            )
        )

    assert adapter.execute_calls == 1
    assert all(
        result.state
        in (
            ResponseActionState.VALIDATING,
            ResponseActionState.APPROVED,
            ResponseActionState.EXECUTING,
            ResponseActionState.SUCCEEDED,
        )
        for result in results
    )
    assert first.store.get_action(action.action_id).state == ResponseActionState.SUCCEEDED
    gb.storage.close()


def test_approval_replay_rejected_for_another_action(tmp_path: Path) -> None:
    gb = make_ghostbrain(db_path=tmp_path / "replay.db", synthetic_mode=True)
    sim = SimulatedExecutionAdapter()
    resp = make_ghostresponse(
        gb,
        approval_verifier=SimulatedApprovalVerifier(),
        execution_adapter=sim,
    )
    _make_action(resp.store, action_id="RSP-REPLAY-1")
    _make_action(resp.store, action_id="RSP-REPLAY-2")
    first_approval = ApprovalToken(
        approval_id="APP-REPLAY",
        incident_id="INC-1",
        exam_id="EX-DEMO2026",
        action_id="RSP-REPLAY-1",
        action_type="NOTIFY_SECURITY_AUTHORITY",
        target_refs=("C001",),
        assessment_version=1,
        policy_version=RESPONSE_POLICY_VERSION,
        assignment_commitment="comm-1",
        approver_id="approver-B",
        approver_role="security_authority",
        issued_at=utc_now_iso(),
        expires_at=utc_expiry_iso(1),
        proof_token="SIM-APPROVED:replay",
    )

    succeeded = resp.executor.execute_action(
        "RSP-REPLAY-1",
        caller=_internal_caller(),
        approval=first_approval,
    )
    replayed = resp.executor.execute_action(
        "RSP-REPLAY-2",
        caller=_internal_caller(),
        approval=first_approval.model_copy(update={"action_id": "RSP-REPLAY-2"}),
    )

    assert succeeded.state == ResponseActionState.SUCCEEDED
    assert replayed.state == ResponseActionState.REJECTED
    assert sim.executed_actions == ["RSP-REPLAY-1"]
    gb.storage.close()


def test_m1_ed25519_verifier_works_with_ghostresponse_and_does_not_execute(tmp_path: Path) -> None:
    gb = make_ghostbrain(db_path=tmp_path / "m1-ed25519.db", synthetic_mode=True)
    private_key, public_key = ed25519_generate()
    verifier = Ed25519ApprovalVerifier(
        [RegisteredApprover("officer-B", "security_authority", public_key)]
    )
    resp = make_ghostresponse(gb, approval_verifier=verifier)

    def signed_approval(action_id: str, approval_id: str) -> ApprovalToken:
        now = datetime.now(timezone.utc).replace(microsecond=0)
        unsigned = ApprovalToken(
            approval_id=approval_id,
            incident_id="INC-1",
            exam_id="EX-DEMO2026",
            action_id=action_id,
            action_type="NOTIFY_SECURITY_AUTHORITY",
            target_refs=("C001",),
            assessment_version=1,
            policy_version=RESPONSE_POLICY_VERSION,
            assignment_commitment="comm-1",
            approver_id="officer-B",
            approver_role="security_authority",
            issued_at=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            expires_at=(now + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            proof_token="unsigned",
        )
        proof = sign_approval(unsigned.model_dump(mode="json"), private_key)
        return unsigned.model_copy(update={"proof_token": proof})

    action = _make_action(resp.store, action_id="RSP-M1-VERIFY")
    approval = signed_approval(action.action_id, "APP-M1-VERIFY")
    assert resp.auth_gateway.verify_action_authorization(
        action, caller=_internal_caller(), approval=approval
    ) == (True, "bound_approval_verified")
    assert not resp.auth_gateway.verify_action_authorization(
        action, caller=_internal_caller(), approval=approval
    )[0]
    assert not verifier.verify(
        approval.model_copy(update={"target_refs": ("C002",)})
    )[0]

    unexecuted_action = _make_action(resp.store, action_id="RSP-M1-NOEXEC")
    result = resp.executor.execute_action(
        unexecuted_action.action_id,
        caller=_internal_caller(),
        approval=signed_approval(unexecuted_action.action_id, "APP-M1-NOEXEC"),
    )
    assert result.state == ResponseActionState.BLOCKED
    assert result.execution_mode == "unexecuted"
    assert result.receipt is None
    gb.storage.close()


@pytest.mark.parametrize(
    "action_type",
    ("RELEASE_PAPER", "PERMANENT_ACCOUNT_REVOCATION", "DELAY_OR_CANCEL_EXAM"),
)
def test_prohibited_high_impact_actions_are_never_executed(tmp_path: Path, action_type: str) -> None:
    gb = make_ghostbrain(db_path=tmp_path / f"{action_type}.db", synthetic_mode=True)
    sim = SimulatedExecutionAdapter()
    resp = make_ghostresponse(
        gb,
        approval_verifier=SimulatedApprovalVerifier(),
        execution_adapter=sim,
    )
    action_id = f"RSP-{action_type}"
    action = _make_action(
        resp.store,
        action_id=action_id,
        action_type=action_type,
        tier=classify_action_tier(action_type),
    )

    result = resp.executor.execute_action(action_id, caller=_internal_caller())

    assert action.action_tier == ActionTier.HIGH_IMPACT
    assert result.state == ResponseActionState.APPROVAL_REQUIRED
    assert result.execution_mode == "unexecuted"
    assert sim.executed_actions == []
    gb.storage.close()
