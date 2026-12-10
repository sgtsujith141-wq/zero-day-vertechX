"""Tests for GhostResponse action lifecycle, authorization gateway, and execution safety."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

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

    # External caller rejected
    _make_action(resp.store, action_id="RSP-A7", tier=ActionTier.LOW_RISK_AUTONOMOUS, action_type="PRESERVE_EVIDENCE")
    assert resp.executor.execute_action("RSP-A7", caller=_external_caller()).state == ResponseActionState.REJECTED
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
    assert first.state == ResponseActionState.FAILED
    assert first.execution_uncertain is True
    assert second.execution_uncertain is True
    assert uncertain_adapter.execute_calls == 1
    assert uncertain_adapter.reconcile_calls == 1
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
